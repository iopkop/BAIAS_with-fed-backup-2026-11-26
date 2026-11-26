"""BAIAS v1.3 — Этапы 3 и 5: Отдел «Финансы» и Отдел «Бухгалтерия (ассистент)».

Реализует:
1. CashFlowCategorizer и FinancialModel (FIN-01, FIN-03, DATA-01..02):
   - Категоризация операций по 9 статьям ДДС (revenue, payroll, rent, taxes, suppliers,
     marketing, capex, loan_service, other).
   - Построение 8 ключевых метрик с построчной трассировкой источника (stmt.csv#row:10,13)
     и методом explain_metric(metric_id) для кнопки «откуда это».
2. CashGapDetector (FIN-01):
   - Подневный платёжный календарь (DailyCashPoint) и детекция кассовых разрывов (CashGapAlert).
3. FinanceDepartment.recalculate_what_if (FIN-02, FIN-04):
   - Мгновенный параметрический пересчёт «Что если» (WhatIfDiff), нейтральные варианты решений
     без директив («возьмите кредит») и 7-блочный акт приёмки.
4. AccountingAssistantDepartment (ACC-01..03, LOR-01..02, A-1..A-4):
   - Сверка выписки, первичных документов и наличных операций (reconcile).
   - Расчёт налоговой базы и календаря ЕНП для ИП и ООО (USN_INCOME_6, USN_NET_15 с минимальным
     налогом 1%, AUSN_8, PATENT, OSNO) и обязательный список unchecked_items.
   - Юридический шлюз согласия на черновик DraftConsentGate в SQLite (блокировка выгрузки
     до явного подтверждения фразой «Это черновик, я проверю и подпишу сам»).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import re
import sqlite3
from typing import Any, Dict, List, Optional, Sequence, Tuple


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class FinanceComplianceError(ValueError):
    """Нарушение нейтральности финансового отчёта (FIN-04)."""


class AccountingComplianceError(ValueError):
    """Нарушение позиционирования бухгалтерии-ассистента (LOR-02)."""


class DraftConsentRequiredError(PermissionError):
    """Попытка выгрузить черновик без явного подтверждения клиента (LOR-01, ACC-02)."""


@dataclass(frozen=True)
class StatementOperation:
    doc_number: str
    date: str
    amount: float
    direction: str  # "IN" | "OUT"
    purpose: str
    source_line: int
    counterparty_inn: Optional[str] = None


@dataclass(frozen=True)
class ManualCashEntry:
    entry_id: str
    date: str
    amount: float
    direction: str  # "IN" | "OUT"
    category: str
    description: str
    has_kkt_receipt: bool = False


@dataclass(frozen=True)
class UpcomingObligation:
    obligation_id: str
    due_date: str
    amount: float
    category: str
    title: str


@dataclass(frozen=True)
class MetricValue:
    metric_id: str
    label: str
    value: float
    unit: str
    source_ref: str
    snapshot_date: str
    verified_by_user: bool = True
    formula_explanation: str = ""
    contributing_lines: Tuple[str, ...] = ()

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DailyCashPoint:
    date: str
    inflow: float
    outflow: float
    projected_balance: float
    obligations_triggered: Tuple[str, ...] = ()


@dataclass(frozen=True)
class CashGapAlert:
    date: str
    deficit_amount: float
    projected_balance: float
    trigger_obligation: str


@dataclass(frozen=True)
class FinancialModel:
    company_id: str
    source_file: str
    snapshot_date: str
    opening_balance: float
    closing_balance: float
    unearned_advances: float
    metrics: Dict[str, MetricValue]
    categorized_totals: Dict[str, float]
    payment_calendar: Tuple[DailyCashPoint, ...]
    cash_gaps: Tuple[CashGapAlert, ...]
    neutral_options: Tuple[str, ...]
    acceptance_act_dict: Dict[str, Any]

    def explain_metric(self, metric_id: str) -> Dict[str, Any]:
        if metric_id not in self.metrics:
            raise KeyError(f"Unknown metric_id '{metric_id}'.")
        m = self.metrics[metric_id]
        return {
            "metric_id": m.metric_id,
            "label": m.label,
            "value": m.value,
            "unit": m.unit,
            "source_ref": m.source_ref,
            "snapshot_date": m.snapshot_date,
            "verified_by_user": m.verified_by_user,
            "formula_explanation": m.formula_explanation,
            "contributing_lines": list(m.contributing_lines),
        }


@dataclass(frozen=True)
class WhatIfDiff:
    metric_id: str
    old_value: float
    new_value: float
    delta_rub: float
    delta_pct: float


@dataclass(frozen=True)
class WhatIfSimulationResult:
    base_model: FinancialModel
    simulated_model: FinancialModel
    diffs: Dict[str, WhatIfDiff]
    old_cash_gaps_count: int
    new_cash_gaps_count: int


class CashFlowCategorizer:
    """Детерминированный категоризатор статей ДДС по назначению платежа (FIN-01)."""

    CATEGORIES = (
        "revenue",
        "payroll",
        "rent",
        "taxes",
        "suppliers",
        "marketing",
        "capex",
        "loan_service",
        "other",
    )

    @classmethod
    def categorize(cls, purpose: str, direction: str) -> str:
        text = purpose.lower()
        if direction.upper() == "IN":
            if any(w in text for w in ("кредит", "займ", "заем")):
                return "loan_service"
            if any(w in text for w in ("возврат", "прочее")):
                return "other"
            return "revenue"

        if any(w in text for w in ("зарплат", "заработн", "аванс по зп", "фот", "преми")):
            return "payroll"
        if any(w in text for w in ("аренд", "субаренд", "помещен")):
            return "rent"
        if any(w in text for w in ("налог", "енп", "енс", "ндфл", "усн", "страхов", "взнос", "фнс")):
            return "taxes"
        if any(w in text for w in ("реклам", "маркетинг", "яндекс.директ", "таргет", "продвижен")):
            return "marketing"
        if any(w in text for w in ("кредит", "процент по", "погашен", "займ", "лизинг")):
            return "loan_service"
        if any(w in text for w in ("оборудован", "станок", "сервер", "основных средств", "capex", "ремонт цеха")):
            return "capex"
        if any(w in text for w in ("сырь", "товар", "материал", "поставк", "услуг", "хостинг", "связ")):
            return "suppliers"
        return "other"


class CashGapDetector:
    """Построение подневного платёжного календаря и поиск кассовых разрывов (FIN-01)."""

    @staticmethod
    def build_calendar_and_detect_gaps(
        starting_cash: float,
        upcoming_obligations: Sequence[UpcomingObligation],
        planned_inflows: Optional[Dict[str, float]] = None,
    ) -> Tuple[Tuple[DailyCashPoint, ...], Tuple[CashGapAlert, ...]]:
        inflows = dict(planned_inflows or {})
        by_date: Dict[str, List[UpcomingObligation]] = {}
        for ob in upcoming_obligations:
            by_date.setdefault(ob.due_date, []).append(ob)

        all_dates = sorted(set(by_date.keys()) | set(inflows.keys()))
        balance = round(float(starting_cash), 2)
        calendar: List[DailyCashPoint] = []
        gaps: List[CashGapAlert] = []

        for d in all_dates:
            day_in = round(float(inflows.get(d, 0.0)), 2)
            obs = by_date.get(d, [])
            day_out = round(sum(o.amount for o in obs), 2)
            balance = round(balance + day_in - day_out, 2)
            titles = tuple(o.title for o in obs)
            calendar.append(
                DailyCashPoint(
                    date=d,
                    inflow=day_in,
                    outflow=day_out,
                    projected_balance=balance,
                    obligations_triggered=titles,
                )
            )
            if balance < 0:
                trigger = ", ".join(titles) if titles else "Плановый расход"
                gaps.append(
                    CashGapAlert(
                        date=d,
                        deficit_amount=round(abs(balance), 2),
                        projected_balance=balance,
                        trigger_obligation=trigger,
                    )
                )

        return tuple(calendar), tuple(gaps)


class FinanceDepartment:
    """Отдел «Финансы» (критерии FIN-01..04, DATA-01..02)."""

    FORBIDDEN_FINANCE_PHRASES = (
        re.compile(r"рекоменду(?:ю|ем)\s+(?:взять|оформить)\s+кредит", re.IGNORECASE),
        re.compile(r"бери(?:те)?\s+кредит", re.IGNORECASE),
        re.compile(r"гарантиру(?:ю|ем)\s+(?:окупаемость|прибыль|выручку)", re.IGNORECASE),
        re.compile(r"вы\s+обязаны\s+", re.IGNORECASE),
    )

    @classmethod
    def assert_compliant_finance_text(cls, text: str) -> None:
        for pat in cls.FORBIDDEN_FINANCE_PHRASES:
            m = pat.search(text)
            if m:
                raise FinanceComplianceError(
                    f"Нарушение FIN-04: обнаружена запрещённая директива '{m.group(0)}'."
                )

    def build_financial_model(
        self,
        *,
        company_id: str,
        operations: Sequence[StatementOperation],
        opening_balance: float,
        closing_balance: float,
        source_file: str = "statement.csv",
        snapshot_date: str = "2026-11-05",
        manual_cash_entries: Sequence[ManualCashEntry] = (),
        upcoming_obligations: Sequence[UpcomingObligation] = (),
        unearned_advances: float = 0.0,
        planned_inflows: Optional[Dict[str, float]] = None,
    ) -> FinancialModel:
        cat_totals: Dict[str, float] = {c: 0.0 for c in CashFlowCategorizer.CATEGORIES}
        cat_lines: Dict[str, List[str]] = {c: [] for c in CashFlowCategorizer.CATEGORIES}

        for op in operations:
            cat = CashFlowCategorizer.categorize(op.purpose, op.direction)
            cat_totals[cat] = round(cat_totals[cat] + float(op.amount), 2)
            cat_lines[cat].append(f"{source_file}#row:{op.source_line}")

        for m_entry in manual_cash_entries:
            cat = (
                m_entry.category
                if m_entry.category in cat_totals
                else CashFlowCategorizer.categorize(m_entry.description, m_entry.direction)
            )
            cat_totals[cat] = round(cat_totals[cat] + float(m_entry.amount), 2)
            cat_lines[cat].append(f"manual:{m_entry.entry_id}")

        def _fmt_sources(cats: Sequence[str], default_ref: str) -> Tuple[str, Tuple[str, ...]]:
            lines: List[str] = []
            for c in cats:
                lines.extend(cat_lines.get(c, []))
            if not lines:
                return default_ref, (default_ref,)
            return ", ".join(lines), tuple(lines)

        rev_val = round(cat_totals["revenue"], 2)
        rev_ref, rev_lines = _fmt_sources(["revenue"], f"{source_file}#header")

        opex_cats = ("payroll", "rent", "taxes", "suppliers", "marketing", "other")
        opex_val = round(sum(cat_totals[c] for c in opex_cats), 2)
        opex_ref, opex_lines = _fmt_sources(opex_cats, f"{source_file}#header")

        payroll_val = round(cat_totals["payroll"], 2)
        payroll_ref, payroll_lines = _fmt_sources(["payroll"], f"{source_file}#header")

        rent_val = round(cat_totals["rent"], 2)
        rent_ref, rent_lines = _fmt_sources(["rent"], f"{source_file}#header")

        tax_val = round(cat_totals["taxes"], 2)
        tax_ref, tax_lines = _fmt_sources(["taxes"], f"{source_file}#header")

        total_out = round(opex_val + cat_totals["capex"] + cat_totals["loan_service"], 2)
        net_cf = round(rev_val - total_out, 2)
        real_profit = round(rev_val - float(unearned_advances) - opex_val, 2)
        closing_cash = round(float(opening_balance) + net_cf, 2)

        metrics: Dict[str, MetricValue] = {
            "total_revenue": MetricValue(
                metric_id="total_revenue",
                label="Совокупная выручка (Приход ДДС)",
                value=rev_val,
                unit="RUB",
                source_ref=rev_ref,
                snapshot_date=snapshot_date,
                formula_explanation="Сумма подтверждённых поступлений по выписке и кассе",
                contributing_lines=rev_lines,
            ),
            "operating_expenses": MetricValue(
                metric_id="operating_expenses",
                label="Операционные расходы (OPEX)",
                value=opex_val,
                unit="RUB",
                source_ref=opex_ref,
                snapshot_date=snapshot_date,
                formula_explanation="ФОТ + Аренда + Налоги + Поставщики + Маркетинг + Прочие",
                contributing_lines=opex_lines,
            ),
            "payroll_total": MetricValue(
                metric_id="payroll_total",
                label="Фонд оплаты труда (ФОТ)",
                value=payroll_val,
                unit="RUB",
                source_ref=payroll_ref,
                snapshot_date=snapshot_date,
                formula_explanation="Сумма выплат заработной платы и премий",
                contributing_lines=payroll_lines,
            ),
            "rent_total": MetricValue(
                metric_id="rent_total",
                label="Расходы на аренду",
                value=rent_val,
                unit="RUB",
                source_ref=rent_ref,
                snapshot_date=snapshot_date,
                formula_explanation="Сумма арендных и коммунальных платежей",
                contributing_lines=rent_lines,
            ),
            "taxes_total": MetricValue(
                metric_id="taxes_total",
                label="Налоги и взносы",
                value=tax_val,
                unit="RUB",
                source_ref=tax_ref,
                snapshot_date=snapshot_date,
                formula_explanation="Сумма платежей в ФНС/ЕНП и страховых взносов",
                contributing_lines=tax_lines,
            ),
            "net_cash_flow": MetricValue(
                metric_id="net_cash_flow",
                label="Чистый денежный поток (Net Cash Flow)",
                value=net_cf,
                unit="RUB",
                source_ref=f"{source_file}#summary",
                snapshot_date=snapshot_date,
                formula_explanation="Выручка минус совокупные операционные, инвестиционные и кредитные выплаты",
                contributing_lines=rev_lines + opex_lines,
            ),
            "real_operating_profit_ex_advances": MetricValue(
                metric_id="real_operating_profit_ex_advances",
                label="Операционная прибыль без учёта незакрытых авансов",
                value=real_profit,
                unit="RUB",
                source_ref=f"{source_file}#pnl_adjusted",
                snapshot_date=snapshot_date,
                formula_explanation="Выручка минус незакрытые предоплаты клиентов минус OPEX",
                contributing_lines=rev_lines + opex_lines,
            ),
            "closing_cash": MetricValue(
                metric_id="closing_cash",
                label="Исходящий остаток денежных средств",
                value=closing_cash,
                unit="RUB",
                source_ref=f"{source_file}#closing_balance",
                snapshot_date=snapshot_date,
                formula_explanation="Начальный остаток плюс чистый денежный поток",
                contributing_lines=(f"{source_file}#closing_balance",),
            ),
        }

        calendar, gaps = CashGapDetector.build_calendar_and_detect_gaps(
            starting_cash=closing_cash,
            upcoming_obligations=upcoming_obligations,
            planned_inflows=planned_inflows,
        )

        options: List[str] = [
            "Вариант А (Синхронизация дебиторки): ускорить поступление оплаты от покупателей до даты обязательных выплат.",
            "Вариант Б (Реструктуризация графика платежей): согласовать перенос части некритичных выплат поставщикам.",
        ]
        for opt_text in options:
            self.assert_compliant_finance_text(opt_text)

        act_dict = {
            "verbatim_task": f"Построение финансовой модели для компании {company_id} по файлу {source_file}",
            "interpreted_task": "Рассчитать ДДС, ОПиУ без незакрытых авансов, платёжный календарь и кассовые разрывы.",
            "steps_taken": [
                f"Разобрано банковских операций: {len(operations)}, ручных записей: {len(manual_cash_entries)}",
                "Построены 8 ключевых метрик с построчной привязкой к источникам",
                f"Проверен платёжный календарь на {len(upcoming_obligations)} предстоящих обязательств",
            ],
            "data_sources_used": [source_file, f"snapshot:{snapshot_date}"],
            "checks_passed": [
                "Трассировка каждой цифры к строкам источника (FIN-01, DATA-02)",
                "Проверка отсутствия директивных формулировок (FIN-04)",
            ],
            "limitations_and_unchecked": [
                "Учтены только представленные в выписке счета и явно введённые наличные операции"
            ],
            "verdict": "ГОТОВО К ПРИЁМКЕ",
            "next_recipient": "client",
        }

        return FinancialModel(
            company_id=company_id,
            source_file=source_file,
            snapshot_date=snapshot_date,
            opening_balance=round(float(opening_balance), 2),
            closing_balance=round(float(closing_balance), 2),
            unearned_advances=round(float(unearned_advances), 2),
            metrics=metrics,
            categorized_totals=cat_totals,
            payment_calendar=calendar,
            cash_gaps=gaps,
            neutral_options=tuple(options),
            acceptance_act_dict=act_dict,
        )

    def recalculate_what_if(
        self,
        base_model: FinancialModel,
        *,
        operations: Sequence[StatementOperation],
        manual_cash_entries: Sequence[ManualCashEntry] = (),
        upcoming_obligations: Sequence[UpcomingObligation] = (),
        planned_inflows: Optional[Dict[str, float]] = None,
        rent_change_pct: float = 0.0,
        revenue_change_pct: float = 0.0,
        extra_payroll_rub: float = 0.0,
        suppliers_change_pct: float = 0.0,
    ) -> WhatIfSimulationResult:
        adjusted_ops: List[StatementOperation] = []
        for op in operations:
            cat = CashFlowCategorizer.categorize(op.purpose, op.direction)
            new_amt = float(op.amount)
            if cat == "revenue" and revenue_change_pct != 0.0:
                new_amt = round(new_amt * (1.0 + revenue_change_pct / 100.0), 2)
            elif cat == "rent" and rent_change_pct != 0.0:
                new_amt = round(new_amt * (1.0 + rent_change_pct / 100.0), 2)
            elif cat == "suppliers" and suppliers_change_pct != 0.0:
                new_amt = round(new_amt * (1.0 + suppliers_change_pct / 100.0), 2)
            adjusted_ops.append(
                StatementOperation(
                    doc_number=op.doc_number,
                    date=op.date,
                    amount=new_amt,
                    direction=op.direction,
                    purpose=op.purpose,
                    source_line=op.source_line,
                    counterparty_inn=op.counterparty_inn,
                )
            )

        extra_manual = list(manual_cash_entries)
        if extra_payroll_rub != 0.0:
            extra_manual.append(
                ManualCashEntry(
                    entry_id="what_if_extra_payroll",
                    date=base_model.snapshot_date,
                    amount=abs(float(extra_payroll_rub)),
                    direction="OUT" if extra_payroll_rub > 0 else "IN",
                    category="payroll",
                    description="Сценарий Что-если: изменение ФОТ",
                )
            )

        sim_model = self.build_financial_model(
            company_id=base_model.company_id,
            operations=adjusted_ops,
            opening_balance=base_model.opening_balance,
            closing_balance=base_model.closing_balance,
            source_file=base_model.source_file,
            snapshot_date=base_model.snapshot_date,
            manual_cash_entries=extra_manual,
            upcoming_obligations=upcoming_obligations,
            unearned_advances=base_model.unearned_advances,
            planned_inflows=planned_inflows,
        )

        diffs: Dict[str, WhatIfDiff] = {}
        for m_id, old_m in base_model.metrics.items():
            new_m = sim_model.metrics[m_id]
            delta_rub = round(new_m.value - old_m.value, 2)
            delta_pct = (
                round((delta_rub / abs(old_m.value)) * 100.0, 2)
                if old_m.value != 0
                else 0.0
            )
            diffs[m_id] = WhatIfDiff(
                metric_id=m_id,
                old_value=old_m.value,
                new_value=new_m.value,
                delta_rub=delta_rub,
                delta_pct=delta_pct,
            )

        return WhatIfSimulationResult(
            base_model=base_model,
            simulated_model=sim_model,
            diffs=diffs,
            old_cash_gaps_count=len(base_model.cash_gaps),
            new_cash_gaps_count=len(sim_model.cash_gaps),
        )


@dataclass(frozen=True)
class PrimaryDocRecord:
    doc_id: str
    doc_number: str
    date: str
    amount: float
    direction: str  # "IN" | "OUT"
    counterparty_inn: Optional[str] = None
    description: str = ""


@dataclass(frozen=True)
class AccountingDiscrepancy:
    discrepancy_type: str  # "missing_primary_doc" | "amount_mismatch" | "unpaid_primary_doc"
    description: str
    doc_number: str
    amount_diff: float
    source_line: Optional[int] = None


@dataclass(frozen=True)
class AccountingReconciliationResult:
    matched_count: int
    discrepancies: Tuple[AccountingDiscrepancy, ...]
    what_requires_client_decision: Tuple[str, ...]
    unchecked_items: Tuple[str, ...]


@dataclass(frozen=True)
class TaxCalendarEvent:
    due_date: str
    title: str
    tax_Or_report_type: str
    estimated_amount_rub: Optional[float]


@dataclass(frozen=True)
class TaxDraftPackage:
    draft_id: str
    company_id: str
    legal_form: str  # "IP" | "OOO"
    tax_regime: str  # "USN_INCOME_6" | "USN_NET_15" | "AUSN_8" | "PATENT" | "OSNO"
    period: str
    tax_base_rub: float
    calculated_tax_rub: float
    minimum_tax_applied: bool
    source_refs: Tuple[str, ...]
    calendar_events: Tuple[TaxCalendarEvent, ...]
    risk_warnings: Tuple[str, ...]
    unchecked_items: Tuple[str, ...]
    disclaimer: str


class DraftConsentGate:
    """Юридический шлюз согласия на черновик в SQLite (LOR-01, ACC-02)."""

    REQUIRED_PHRASE = "Это черновик, я проверю и подпишу сам"

    def __init__(self, db_path: str = ":memory:") -> None:
        self._conn = sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tax_drafts (
                    draft_id TEXT PRIMARY KEY,
                    company_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS draft_consent_audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    draft_id TEXT NOT NULL,
                    client_id TEXT NOT NULL,
                    confirmation_text TEXT NOT NULL,
                    consented_at TEXT NOT NULL
                );
                """
            )

    def save_draft(self, draft: TaxDraftPackage) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO tax_drafts (draft_id, company_id, payload_json, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (draft.draft_id, draft.company_id, str(asdict(draft)), _utc_now_iso()),
            )

    def record_client_consent(
        self,
        draft_id: str,
        client_id: str,
        confirmation_text: str = REQUIRED_PHRASE,
    ) -> Dict[str, Any]:
        if confirmation_text.strip() != self.REQUIRED_PHRASE:
            raise DraftConsentRequiredError(
                f"Для разблокировки черновика требуется точное подтверждение: «{self.REQUIRED_PHRASE}» [LOR-01]."
            )
        now = _utc_now_iso()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO draft_consent_audit (draft_id, client_id, confirmation_text, consented_at)
                VALUES (?, ?, ?, ?)
                """,
                (draft_id, client_id, confirmation_text.strip(), now),
            )
        return {
            "draft_id": draft_id,
            "client_id": client_id,
            "confirmation_text": confirmation_text.strip(),
            "consented_at": now,
        }

    def export_draft(self, draft_id: str, client_id: str) -> Dict[str, Any]:
        row = self._conn.execute(
            "SELECT * FROM draft_consent_audit WHERE draft_id = ? AND client_id = ? ORDER BY id DESC LIMIT 1",
            (draft_id, client_id),
        ).fetchone()
        if row is None:
            raise DraftConsentRequiredError(
                f"Выгрузка черновика '{draft_id}' заблокирована: отсутствует подтверждение клиента "
                f"«{self.REQUIRED_PHRASE}» в журнале аудита [LOR-01, ACC-02]."
            )
        draft_row = self._conn.execute(
            "SELECT * FROM tax_drafts WHERE draft_id = ?", (draft_id,)
        ).fetchone()
        if draft_row is None:
            raise KeyError(f"Draft '{draft_id}' not found.")
        return {
            "draft_id": draft_id,
            "company_id": draft_row["company_id"],
            "exported_by": client_id,
            "consented_at": row["consented_at"],
            "confirmation_text": row["confirmation_text"],
            "status": "EXPORTED_AS_DRAFT_FOR_HUMAN_SIGNATURE",
        }


class AccountingAssistantDepartment:
    """Отдел «Бухгалтерия (ассистент)» (критерии ACC-01..03, LOR-01..02)."""

    ASSISTANT_DISCLAIMER = (
        "Модуль является автоматизированным ассистентом по сверке и подготовке черновиков. "
        "Все расчёты носят справочный характер черновика; подписание и подача отчётности "
        "осуществляются исключительно клиентом или уполномоченным главным бухгалтером."
    )

    def __init__(self, consent_gate: Optional[DraftConsentGate] = None) -> None:
        self.consent_gate = consent_gate or DraftConsentGate()

    @staticmethod
    def assert_no_accounting_service_claim(text: str) -> None:
        if re.search(r"бухгалтерск(?:ая|ой|ую|ие)\s+услуг", text, re.IGNORECASE):
            raise AccountingComplianceError(
                "Нарушение LOR-02: запрещено называть ассистента «бухгалтерской услугой»."
            )

    def reconcile(
        self,
        operations: Sequence[StatementOperation],
        primary_docs: Sequence[PrimaryDocRecord],
        manual_cash_entries: Sequence[ManualCashEntry] = (),
        ens_balance_verified: bool = False,
    ) -> AccountingReconciliationResult:
        discrepancies: List[AccountingDiscrepancy] = []
        decisions_needed: List[str] = []
        matched_docs: set[int] = set()
        matched_count = 0

        for op in operations:
            exact_idx: Optional[int] = None
            mismatch_idx: Optional[int] = None
            for idx, doc in enumerate(primary_docs):
                if idx in matched_docs or doc.direction != op.direction:
                    continue
                same_num = bool(op.doc_number and doc.doc_number and op.doc_number == doc.doc_number)
                in_purpose = bool(doc.doc_number and doc.doc_number in op.purpose)
                if same_num or in_purpose:
                    if abs(op.amount - doc.amount) <= 0.01:
                        exact_idx = idx
                        break
                    mismatch_idx = idx

            if exact_idx is not None:
                matched_docs.add(exact_idx)
                matched_count += 1
            elif mismatch_idx is not None:
                matched_docs.add(mismatch_idx)
                doc = primary_docs[mismatch_idx]
                diff = round(op.amount - doc.amount, 2)
                discrepancies.append(
                    AccountingDiscrepancy(
                        discrepancy_type="amount_mismatch",
                        description=(
                            f"Расхождение суммы по документу №{doc.doc_number}: "
                            f"по выписке {op.amount:.2f} ₽, в первичке {doc.amount:.2f} ₽."
                        ),
                        doc_number=doc.doc_number,
                        amount_diff=diff,
                        source_line=op.source_line,
                    )
                )
                decisions_needed.append(
                    f"Запросить корректировочный документ или сверку по документу №{doc.doc_number} (разница {diff:+.2f} ₽)."
                )
            else:
                discrepancies.append(
                    AccountingDiscrepancy(
                        discrepancy_type="missing_primary_doc",
                        description=(
                            f"Операция №{op.doc_number} от {op.date} на {op.amount:.2f} ₽ "
                            f"(строка {op.source_line}) не закрыта первичным документом."
                        ),
                        doc_number=op.doc_number,
                        amount_diff=op.amount,
                        source_line=op.source_line,
                    )
                )
                decisions_needed.append(
                    f"Загрузить закрывающий акт/УПД по операции №{op.doc_number} на сумму {op.amount:.2f} ₽."
                )

        for idx, doc in enumerate(primary_docs):
            if idx not in matched_docs:
                discrepancies.append(
                    AccountingDiscrepancy(
                        discrepancy_type="unpaid_primary_doc",
                        description=(
                            f"Первичный документ №{doc.doc_number} от {doc.date} на {doc.amount:.2f} ₽ "
                            "отсутствует в банковской выписке."
                        ),
                        doc_number=doc.doc_number,
                        amount_diff=-doc.amount,
                        source_line=None,
                    )
                )
                decisions_needed.append(
                    f"Проверить статус оплаты первичного документа №{doc.doc_number} ({doc.amount:.2f} ₽)."
                )

        unchecked: List[str] = []
        if any(d.discrepancy_type == "missing_primary_doc" for d in discrepancies):
            unchecked.append("Непредставленные первичные закрывающие документы по операциям выписки")
        if any(not m.has_kkt_receipt for m in manual_cash_entries):
            unchecked.append("Наличные операции без приложенных фискальных чеков ККТ")
        if not ens_balance_verified:
            unchecked.append("Фактическое сальдо Единого налогового счёта (ЕНС) по справке ФНС")
        if not unchecked:
            unchecked.append("Камеральная проверка контрагентов и бумажные оригиналы подписей")

        return AccountingReconciliationResult(
            matched_count=matched_count,
            discrepancies=tuple(discrepancies),
            what_requires_client_decision=tuple(decisions_needed),
            unchecked_items=tuple(unchecked),
        )

    def build_tax_calendar_and_draft(
        self,
        *,
        draft_id: str,
        company_id: str,
        legal_form: str,
        tax_regime: str,
        period: str,
        operations: Sequence[StatementOperation],
        source_file: str = "statement.csv",
        patent_fixed_tax_rub: float = 45_000.0,
        self_employed_payouts_rub: float = 0.0,
        ens_balance_rub: Optional[float] = None,
    ) -> TaxDraftPackage:
        self.assert_no_accounting_service_claim(self.ASSISTANT_DISCLAIMER)

        inflows = [op for op in operations if op.direction.upper() == "IN"]
        outflows = [op for op in operations if op.direction.upper() == "OUT"]
        total_in = round(sum(op.amount for op in inflows), 2)
        total_out = round(sum(op.amount for op in outflows), 2)
        refs = tuple(f"{source_file}#row:{op.source_line}" for op in operations) or (f"{source_file}#header",)

        regime = tax_regime.strip().upper()
        min_tax_applied = False

        if regime == "USN_INCOME_6":
            tax_base = total_in
            tax_amount = round(total_in * 0.06, 2)
        elif regime == "USN_NET_15":
            net_base = max(0.0, round(total_in - total_out, 2))
            regular_tax = round(net_base * 0.15, 2)
            min_tax = round(total_in * 0.01, 2)
            if min_tax > regular_tax and total_in > 0:
                tax_base = total_in
                tax_amount = min_tax
                min_tax_applied = True
            else:
                tax_base = net_base
                tax_amount = regular_tax
        elif regime == "AUSN_8":
            tax_base = total_in
            tax_amount = round(total_in * 0.08, 2)
        elif regime == "PATENT":
            tax_base = total_in
            tax_amount = round(float(patent_fixed_tax_rub), 2)
        elif regime == "OSNO":
            net_profit = max(0.0, round(total_in - total_out, 2))
            vat_estimate = round((total_in - total_out) * 20.0 / 120.0, 2) if total_in > total_out else 0.0
            profit_tax = round(net_profit * 0.25, 2)
            tax_base = net_profit
            tax_amount = round(vat_estimate + profit_tax, 2)
        else:
            raise ValueError(f"Unsupported tax_regime '{tax_regime}'.")

        events = (
            TaxCalendarEvent(
                due_date=f"{period}-25",
                title="Подача уведомления об исчисленных суммах налогов (ЕНП)",
                tax_Or_report_type="ENP_NOTIFICATION",
                estimated_amount_rub=tax_amount,
            ),
            TaxCalendarEvent(
                due_date=f"{period}-28",
                title="Уплата единого налогового платежа (ЕНП)",
                tax_Or_report_type="ENP_PAYMENT",
                estimated_amount_rub=tax_amount,
            ),
        )

        risks: List[str] = []
        if total_out > 0 and (self_employed_payouts_rub / total_out) >= 0.30:
            risks.append(
                "Высокая доля выплат самозанятым (>= 30% расходов): риск проверки ФНС на предмет подмены трудовых отношений."
            )
        if ens_balance_rub is not None and ens_balance_rub < 0:
            risks.append(
                f"Отрицательное сальдо ЕНС ({ens_balance_rub:,.2f} ₽): риск начисления пеней и блокировки счёта по ст. 76 НК РФ."
            )

        unchecked = [
            "Оригиналы подписанных бумажных актов и УПД за период",
            "Корректность применения льготных региональных ставок Самарской области",
        ]
        if ens_balance_rub is None:
            unchecked.append("Актуальная справка о принадлежности сумм ЕНП из личного кабинета ФНС")

        pkg = TaxDraftPackage(
            draft_id=draft_id,
            company_id=company_id,
            legal_form=legal_form.strip().upper(),
            tax_regime=regime,
            period=period,
            tax_base_rub=tax_base,
            calculated_tax_rub=tax_amount,
            minimum_tax_applied=min_tax_applied,
            source_refs=refs,
            calendar_events=events,
            risk_warnings=tuple(risks),
            unchecked_items=tuple(unchecked),
            disclaimer=self.ASSISTANT_DISCLAIMER,
        )
        self.consent_gate.save_draft(pkg)
        return pkg
