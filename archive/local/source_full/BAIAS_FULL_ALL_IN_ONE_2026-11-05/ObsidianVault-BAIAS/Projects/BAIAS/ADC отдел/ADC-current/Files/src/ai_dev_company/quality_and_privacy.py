"""
Модуль контроля качества, безопасности 152-ФЗ и первичных данных (BAIAS ТЗ v1.3, Этап 1–3).

Включает:
1. PIIScrubber — обезличивание и восстановление ПДн по 152-ФЗ (ИНН, расчётные счета, телефоны РФ, email, ФИО).
2. QualityController — независимый от CEO контролёр качества (CORE-05, Q-01..03, FIN-04, DEV-05, LOR-01..02, ACC-03).
3. ITProjectPassport — валидатор паспорта IT-проекта и статический сканер безопасности кода (IT-04, IT-05).
4. BankStatementParser — детерминированный парсер выписок 1CClientBankExchange и CSV и сверка первички (DATA-01, FIN-01, ACC-01).
"""

from __future__ import annotations

import csv
import datetime
import io
import json
import re
from dataclasses import dataclass, field
from typing import Any, Callable, ClassVar, Dict, List, Optional, Tuple, Union


@dataclass
class ScrubResult:
    """Результат обезличивания текста перед отправкой во внешнюю LLM."""
    scrubbed_text: str
    mapping: Dict[str, str]


class PIIScrubber:
    """
    Обезличиватель персональных и чувствительных данных по 152-ФЗ.
    Заменяет российские ИНН (10/12 цифр), расчётные/корр. счета (20 цифр: 40702, 40802, 40817, 30101),
    телефоны РФ, email и ФИО на обратимые плейсхолдеры (<INN_1>, <ACCOUNT_1>, <PHONE_1>, <EMAIL_1>, <PERSON_1>).
    """

    ACCOUNT_PATTERN = re.compile(r"(?<!\d)(?:40702|40802|40817|30101)\d{15}(?!\d)")
    EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
    PHONE_PATTERN = re.compile(
        r"(?<!\d)(?:\+7|8)[\s\-]?(?:\(\d{3}\)|\d{3})[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2}(?!\d)"
    )
    INN_PATTERN = re.compile(r"(?<!\d)(?:\d{12}|\d{10})(?!\d)")

    FIO_STOPWORDS = {
        "Договор", "Счёт", "Счет", "Акт", "Отчёт", "Отчет", "Компания", "Общество",
        "Клиент", "Плательщик", "Получатель", "Директор", "Генеральный", "Главный",
        "Бухгалтер", "Менеджер", "Банк", "Оплата", "Сумма", "Итого", "Выписка",
        "Перевод", "Возврат", "Аванс", "Зарплата", "Премия", "Налог", "Уведомление",
        "Уважаемый", "Уважаемая", "Здравствуйте", "Добрый", "Приложение", "Раздел",
        "Таблица", "Проект", "Задача", "Финансы", "Развитие", "Бухгалтерия", "Отдел",
        "Паспорт", "Результат", "Контроль", "Качество", "Безопасность", "Система",
        "Платформа", "Модуль", "Проверка", "Сверка", "Документ", "Накладная", "УПД",
        "Москва", "Россия", "Санкт", "Петербург", "Январь", "Февраль", "Март",
        "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
    }

    PERSON_INITIALS_PATTERN = re.compile(
        r"\b([А-ЯЁ][а-яё]{1,35}(?:-[А-ЯЁ][а-яё]{1,35})?)\s+([А-ЯЁ]\.\s?[А-ЯЁ]\.)"
    )

    PERSON_FULL_PATTERN = re.compile(
        r"\b([А-ЯЁ][а-яё]{1,35}(?:-[А-ЯЁ][а-яё]{1,35})?)\s+"
        r"([А-ЯЁ][а-яё]{1,25})\s+"
        r"([А-ЯЁ][а-яё]{2,30}(?:ович|евич|ич|овна|евна|ична|инична|"
        r"овича|евича|ича|овны|евны|ичны|иничны|"
        r"овичу|евичу|ичу|овне|евне|ичне|иничне|"
        r"овичем|евичем|ичем|овной|евной|ичной|иничной|"
        r"овиче|евиче|иче))\b"
    )

    @staticmethod
    def is_valid_inn_checksum(inn: str) -> bool:
        """Проверка контрольного разряда ИНН (10 или 12 цифр) по алгоритму ФНС РФ."""
        if not inn.isdigit():
            return False
        digits = [int(d) for d in inn]
        if len(digits) == 10:
            weights = (2, 4, 10, 3, 5, 9, 4, 6, 8)
            checksum = sum(w * d for w, d in zip(weights, digits[:9])) % 11 % 10
            return checksum == digits[9]
        if len(digits) == 12:
            w1 = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
            w2 = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
            c1 = sum(w * d for w, d in zip(w1, digits[:10])) % 11 % 10
            c2 = sum(w * d for w, d in zip(w2, digits[:11])) % 11 % 10
            return c1 == digits[10] and c2 == digits[11]
        return False

    def __init__(self, strict_inn_checksum: bool = False) -> None:
        self.strict_inn_checksum = strict_inn_checksum

    def scrub(self, text: str) -> Tuple[str, Dict[str, str]]:
        mapping: Dict[str, str] = {}
        reverse_mapping: Dict[Tuple[str, str], str] = {}
        counters: Dict[str, int] = {
            "ACCOUNT": 0,
            "EMAIL": 0,
            "PHONE": 0,
            "INN": 0,
            "PERSON": 0,
        }

        def get_or_create_placeholder(category: str, raw_value: str) -> str:
            key = (category, raw_value)
            if key in reverse_mapping:
                return reverse_mapping[key]
            counters[category] += 1
            placeholder = f"<{category}_{counters[category]}>"
            mapping[placeholder] = raw_value
            reverse_mapping[key] = placeholder
            return placeholder

        result = text
        result = self.ACCOUNT_PATTERN.sub(
            lambda m: get_or_create_placeholder("ACCOUNT", m.group(0)),
            result,
        )
        result = self.EMAIL_PATTERN.sub(
            lambda m: get_or_create_placeholder("EMAIL", m.group(0)),
            result,
        )
        result = self.PHONE_PATTERN.sub(
            lambda m: get_or_create_placeholder("PHONE", m.group(0)),
            result,
        )

        def replace_inn(match: re.Match[str]) -> str:
            val = match.group(0)
            if self.strict_inn_checksum and not self.is_valid_inn_checksum(val):
                return val
            return get_or_create_placeholder("INN", val)

        result = self.INN_PATTERN.sub(replace_inn, result)

        def replace_full_person(match: re.Match[str]) -> str:
            surname, name, _ = match.group(1), match.group(2), match.group(3)
            if surname in self.FIO_STOPWORDS or name in self.FIO_STOPWORDS:
                return match.group(0)
            return get_or_create_placeholder("PERSON", match.group(0))

        result = self.PERSON_FULL_PATTERN.sub(replace_full_person, result)

        def replace_initials_person(match: re.Match[str]) -> str:
            surname = match.group(1)
            if surname in self.FIO_STOPWORDS:
                return match.group(0)
            return get_or_create_placeholder("PERSON", match.group(0))

        result = self.PERSON_INITIALS_PATTERN.sub(replace_initials_person, result)

        return result, mapping

    def scrub_with_result(self, text: str) -> ScrubResult:
        scrubbed_text, mapping = self.scrub(text)
        return ScrubResult(scrubbed_text=scrubbed_text, mapping=mapping)

    @staticmethod
    def restore(text: str, mapping: Dict[str, str]) -> str:
        if not mapping:
            return text
        restored = text
        for placeholder in sorted(mapping.keys(), key=len, reverse=True):
            restored = restored.replace(placeholder, mapping[placeholder])
        return restored


@dataclass
class MetricClaim:
    """Числовая метрика в отчёте с привязкой к источнику из профиля/выписки."""
    name: str
    value: float
    source_id: Optional[str] = None
    source_line: Optional[int] = None
    department: str = "general"


@dataclass
class DepartmentArtifact:
    """Артефакт/данные конкретного отдела по одной компании для межведомственной сверки (CORE-05)."""
    department: str
    company_id: str
    metrics: Dict[str, float]
    positions: Dict[str, str] = field(default_factory=dict)
    consequences: Dict[str, str] = field(default_factory=dict)


@dataclass
class DisputeCard:
    """Карточка спора между отделами (CORE-05)."""
    company_id: str
    metric_name: str
    department_a: str
    position_a: str
    value_a: float
    consequences_a: str
    department_b: str
    position_b: str
    value_b: float
    consequences_b: str
    requires_human_decision: bool = True
    created_at: str = field(
        default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat()
    )


@dataclass
class ProhibitionViolation:
    """Нарушение запрещённых директив (FIN-04, DEV-05, LOR-02)."""
    rule_code: str
    department: str
    matched_phrase: str
    explanation: str


@dataclass
class QualityReport:
    """Итоговый вердикт контролёра качества по стандарту «серьёзного результата» (§8.1, Q-01)."""
    passed: bool
    metrics_grounded: bool
    no_internal_contradictions: bool
    third_party_ready: bool
    click_verifiable: bool
    ungrounded_metrics: List[str] = field(default_factory=list)
    placeholder_violations: List[str] = field(default_factory=list)
    prohibition_violations: List[ProhibitionViolation] = field(default_factory=list)
    disputes: List[DisputeCard] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)


@dataclass
class TaskReturnRecord:
    """Запись об итерации возврата задачи клиентом на доработку (Q-02, Q-03)."""
    iteration: int
    comment: str
    timestamp: str


@dataclass
class TaskAcceptanceState:
    """Состояние задачи в контуре двойной приёмки и возвратов (Q-02, Q-03)."""
    task_id: str
    status: str = "in_review"
    internal_qc_passed: bool = False
    client_accepted: bool = False
    return_count: int = 0
    return_history: List[TaskReturnRecord] = field(default_factory=list)


class QualityController:
    """Независимый от CEO контролёр качества (CORE-05, Q-01..03, FIN-04, DEV-05, LOR-01..02, ACC-03)."""

    PLACEHOLDER_PATTERNS = [
        re.compile(r"\bTODO\b", re.IGNORECASE),
        re.compile(r"\bFIXME\b", re.IGNORECASE),
        re.compile(r"\bTBD\b", re.IGNORECASE),
        re.compile(r"\bplaceholder\b", re.IGNORECASE),
        re.compile(r"\bзаглушка\b", re.IGNORECASE),
        re.compile(r"\bвставьте\s+данные\b", re.IGNORECASE),
        re.compile(r"\bзаполнить\s+позже\b", re.IGNORECASE),
        re.compile(r"\[\s*(?:insert|todo|заполнить|указать|вставить)[^\]]*\]", re.IGNORECASE),
        re.compile(r"\{\{\s*[^}]+\s*\}\}"),
    ]

    FIN_DEV_PROHIBITED_PATTERNS: List[Tuple[str, re.Pattern[str], str]] = [
        (
            "FIN-04",
            re.compile(r"рекоменду(?:ю|ем)\s+(?:взять|оформить|получить)\s+кредит", re.IGNORECASE),
            "Финансы/Развитие не имеют права принимать решение о привлечении кредита за клиента.",
        ),
        (
            "FIN-04",
            re.compile(r"бери(?:те)?\s+кредит", re.IGNORECASE),
            "Прямое указание взять кредит нарушает запрет на принятие финансовых решений за клиента.",
        ),
        (
            "DEV-05",
            re.compile(r"гарантиру(?:ю|ем)\s+(?:окупаемость|прибыль|доходность|выручку|рост)", re.IGNORECASE),
            "Запрещено гарантировать финансовую окупаемость или коммерческий результат.",
        ),
        (
            "FIN-04",
            re.compile(r"стопроцентн(?:ая|ую)\s+окупаемость", re.IGNORECASE),
            "Запрещено обещать безусловную окупаемость.",
        ),
        (
            "DEV-05",
            re.compile(r"вы\s+обязаны\s+(?:инвестировать|вложить|купить|уволить|закрыть)", re.IGNORECASE),
            "Директивное навязывание управленческих решений клиенту запрещено.",
        ),
        (
            "FIN-04",
            re.compile(r"принима(?:ю|ем)\s+решение\s+за\s+вас", re.IGNORECASE),
            "Платформа готовит варианты и расчёты, но не принимает решения за клиента.",
        ),
    ]

    ACCOUNTING_PROHIBITED_PATTERNS: List[Tuple[str, re.Pattern[str], str]] = [
        (
            "LOR-02",
            re.compile(r"бухгалтерск(?:ая|ой|ую|ие)\s+услуг(?:а|и|ой|у)", re.IGNORECASE),
            "Бухгалтерия-ассистент является информационно-аналитическим модулем, а не «бухгалтерской услугой».",
        ),
        (
            "LOR-02",
            re.compile(r"оказыва(?:ю|ем)\s+бухгалтерск(?:ие|ую)\s+услуг", re.IGNORECASE),
            "Позиционирование модуля как оказания бухгалтерских услуг запрещено (LOR-02).",
        ),
        (
            "ACC-03",
            re.compile(r"официальн(?:ый|ым)\s+бухгалтер(?:ом)?\s+компании", re.IGNORECASE),
            "Ассистент не замещает главного бухгалтера и не подписывает отчётность.",
        ),
    ]

    BUDGET_LIMIT_PAIRS: List[Tuple[str, str, str]] = [
        ("planned_fot", "available_fot_limit", "Плановый ФОТ превышает доступный лимит ФОТ"),
        ("ФОТ", "лимит_ФОТ", "Плановый ФОТ превышает доступный лимит ФОТ"),
        ("planned_capex", "available_capex_limit", "Плановый CAPEX превышает доступный лимит CAPEX"),
        ("marketing_budget", "available_marketing_limit", "Бюджет маркетинга превышает доступный лимит"),
    ]

    def __init__(self, max_returns_before_escalation: int = 3) -> None:
        self.max_returns_before_escalation = max_returns_before_escalation
        self._tasks: Dict[str, TaskAcceptanceState] = {}

    def scan_prohibited_directives(
        self, text: str, department: Optional[str] = None
    ) -> List[ProhibitionViolation]:
        violations: List[ProhibitionViolation] = []
        dept_norm = (department or "all").lower()

        if dept_norm in ("all", "finance", "финансы", "development", "развитие", "general"):
            for code, pattern, explanation in self.FIN_DEV_PROHIBITED_PATTERNS:
                for match in pattern.finditer(text):
                    violations.append(
                        ProhibitionViolation(
                            rule_code=code,
                            department=department or "finance/development",
                            matched_phrase=match.group(0),
                            explanation=explanation,
                        )
                    )

        if dept_norm in ("all", "accounting", "бухгалтерия", "general"):
            for code, pattern, explanation in self.ACCOUNTING_PROHIBITED_PATTERNS:
                for match in pattern.finditer(text):
                    violations.append(
                        ProhibitionViolation(
                            rule_code=code,
                            department=department or "accounting",
                            matched_phrase=match.group(0),
                            explanation=explanation,
                        )
                    )

        return violations

    def check_third_party_ready(self, text: str) -> Tuple[bool, List[str]]:
        found_markers: List[str] = []
        for pattern in self.PLACEHOLDER_PATTERNS:
            for match in pattern.finditer(text):
                found_markers.append(match.group(0))
        return (len(found_markers) == 0, found_markers)

    def check_metrics_grounding(
        self,
        report_text: str,
        metrics: List[MetricClaim],
        valid_sources: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bool, List[str]]:
        ungrounded: List[str] = []
        numbers_in_text = re.findall(
            r"(?<![A-Za-zА-Яа-яЁё0-9_])\d+(?:[.,]\d+)?(?![A-Za-zА-Яа-яЁё0-9_])",
            report_text,
        )
        if numbers_in_text and not metrics:
            ungrounded.append("Отчёт содержит числовые значения, но реестр привязки метрик к источникам пуст.")
            return False, ungrounded

        for m in metrics:
            if not m.source_id or not str(m.source_id).strip():
                ungrounded.append(f"Метрика '{m.name}' ({m.value}) не имеет привязку к источнику (source_id).")
                continue
            if valid_sources is not None and m.source_id not in valid_sources:
                ungrounded.append(
                    f"Метрика '{m.name}' ({m.value}) ссылается на неизвестный источник '{m.source_id}'."
                )

        return (len(ungrounded) == 0, ungrounded)

    def detect_contradictions(
        self, artifacts: List[DepartmentArtifact], tolerance: float = 1e-6
    ) -> List[DisputeCard]:
        disputes: List[DisputeCard] = []
        seen_dispute_keys: set[Tuple[str, str, str, str]] = set()

        by_company: Dict[str, List[DepartmentArtifact]] = {}
        for art in artifacts:
            by_company.setdefault(art.company_id, []).append(art)

        for company_id, comp_artifacts in by_company.items():
            n = len(comp_artifacts)
            for i in range(n):
                for j in range(i + 1, n):
                    art_a = comp_artifacts[i]
                    art_b = comp_artifacts[j]
                    if art_a.department == art_b.department:
                        continue

                    shared_metrics = set(art_a.metrics.keys()) & set(art_b.metrics.keys())
                    for metric in sorted(shared_metrics):
                        val_a = float(art_a.metrics[metric])
                        val_b = float(art_b.metrics[metric])
                        if abs(val_a - val_b) > tolerance:
                            d_key = (company_id, metric, art_a.department, art_b.department)
                            if d_key not in seen_dispute_keys:
                                seen_dispute_keys.add(d_key)
                                pos_a = art_a.positions.get(
                                    metric,
                                    f"Отдел '{art_a.department}' заявляет значение '{metric}' = {val_a:,.2f}",
                                )
                                pos_b = art_b.positions.get(
                                    metric,
                                    f"Отдел '{art_b.department}' устанавливает значение '{metric}' = {val_b:,.2f}",
                                )
                                cons_a = art_a.consequences.get(
                                    metric,
                                    f"Принятие позиции '{art_a.department}' ({val_a:,.2f}) потребует пересмотра лимитов смежного отдела '{art_b.department}'.",
                                )
                                cons_b = art_b.consequences.get(
                                    metric,
                                    f"Принятие позиции '{art_b.department}' ({val_b:,.2f}) ограничит планы отдела '{art_a.department}'.",
                                )
                                disputes.append(
                                    DisputeCard(
                                        company_id=company_id,
                                        metric_name=metric,
                                        department_a=art_a.department,
                                        position_a=pos_a,
                                        value_a=val_a,
                                        consequences_a=cons_a,
                                        department_b=art_b.department,
                                        position_b=pos_b,
                                        value_b=val_b,
                                        consequences_b=cons_b,
                                        requires_human_decision=True,
                                    )
                                )

                    for planned_key, limit_key, _ in self.BUDGET_LIMIT_PAIRS:
                        for (planner, limiter) in ((art_a, art_b), (art_b, art_a)):
                            if planned_key in planner.metrics and limit_key in limiter.metrics:
                                val_plan = float(planner.metrics[planned_key])
                                val_limit = float(limiter.metrics[limit_key])
                                if val_plan > val_limit + tolerance:
                                    metric_label = f"{planned_key} vs {limit_key}"
                                    d_key = (company_id, metric_label, planner.department, limiter.department)
                                    if d_key not in seen_dispute_keys:
                                        seen_dispute_keys.add(d_key)
                                        pos_a = planner.positions.get(
                                            planned_key,
                                            f"{planner.department}: плановый показатель '{planned_key}' = {val_plan:,.2f}",
                                        )
                                        pos_b = limiter.positions.get(
                                            limit_key,
                                            f"{limiter.department}: доступный лимит '{limit_key}' = {val_limit:,.2f}",
                                        )
                                        cons_a = planner.consequences.get(
                                            planned_key,
                                            f"Утверждение плана '{planner.department}' ({val_plan:,.2f}) приведёт к кассовому разрыву или превышению лимита на {val_plan - val_limit:,.2f}.",
                                        )
                                        cons_b = limiter.consequences.get(
                                            limit_key,
                                            f"Сохранение лимита '{limiter.department}' ({val_limit:,.2f}) потребует сокращения программы найма/расходов в отделе '{planner.department}'.",
                                        )
                                        disputes.append(
                                            DisputeCard(
                                                company_id=company_id,
                                                metric_name=metric_label,
                                                department_a=planner.department,
                                                position_a=pos_a,
                                                value_a=val_plan,
                                                consequences_a=cons_a,
                                                department_b=limiter.department,
                                                position_b=pos_b,
                                                value_b=val_limit,
                                                consequences_b=cons_b,
                                                requires_human_decision=True,
                                            )
                                        )

        return disputes

    def evaluate_serious_result(
        self,
        report_text: str,
        metrics: List[MetricClaim],
        department_artifacts: Optional[List[DepartmentArtifact]] = None,
        valid_sources: Optional[Dict[str, Any]] = None,
        verification_action: Optional[Union[Callable[[], bool], str]] = None,
        department: Optional[str] = None,
    ) -> QualityReport:
        reasons: List[str] = []

        metrics_grounded, ungrounded_metrics = self.check_metrics_grounding(
            report_text=report_text, metrics=metrics, valid_sources=valid_sources
        )
        if not metrics_grounded:
            reasons.extend(ungrounded_metrics)

        disputes: List[DisputeCard] = []
        if department_artifacts:
            disputes = self.detect_contradictions(department_artifacts)
        no_internal_contradictions = len(disputes) == 0
        if not no_internal_contradictions:
            reasons.append(
                f"Обнаружены межведомственные противоречия ({len(disputes)} шт.), сформированы DisputeCard для решения человеком."
            )

        third_party_ready, placeholder_violations = self.check_third_party_ready(report_text)
        if not third_party_ready:
            reasons.append(
                f"Обнаружены незаполненные маркеры/заглушки: {', '.join(placeholder_violations)}"
            )

        click_verifiable = False
        if callable(verification_action):
            try:
                click_verifiable = bool(verification_action())
            except Exception as exc:
                click_verifiable = False
                reasons.append(f"Ошибка при выполнении проверки нажатием: {exc}")
        elif isinstance(verification_action, str):
            click_verifiable = len(verification_action.strip()) > 0
        if not click_verifiable:
            reasons.append("Отсутствует или не прошла быстрая проверка нажатием (click_verifiable=False).")

        prohibition_violations = self.scan_prohibited_directives(report_text, department=department)
        if prohibition_violations:
            for v in prohibition_violations:
                reasons.append(
                    f"[{v.rule_code}] Запрещённая директива ({v.department}): '{v.matched_phrase}' — {v.explanation}"
                )

        passed = (
            metrics_grounded
            and no_internal_contradictions
            and third_party_ready
            and click_verifiable
            and len(prohibition_violations) == 0
        )

        return QualityReport(
            passed=passed,
            metrics_grounded=metrics_grounded,
            no_internal_contradictions=no_internal_contradictions,
            third_party_ready=third_party_ready,
            click_verifiable=click_verifiable,
            ungrounded_metrics=ungrounded_metrics,
            placeholder_violations=placeholder_violations,
            prohibition_violations=prohibition_violations,
            disputes=disputes,
            reasons=reasons,
        )

    def register_task(self, task_id: str, internal_qc_passed: bool = True) -> TaskAcceptanceState:
        status = "internal_qc_passed" if internal_qc_passed else "in_review"
        state = TaskAcceptanceState(
            task_id=task_id,
            status=status,
            internal_qc_passed=internal_qc_passed,
        )
        self._tasks[task_id] = state
        return state

    def pass_internal_qc(self, task_id: str) -> TaskAcceptanceState:
        state = self._tasks.setdefault(task_id, TaskAcceptanceState(task_id=task_id))
        state.internal_qc_passed = True
        if state.status in ("in_review", "needs_revision"):
            state.status = "internal_qc_passed"
        return state

    def accept_by_client(self, task_id: str) -> TaskAcceptanceState:
        state = self._tasks.setdefault(task_id, TaskAcceptanceState(task_id=task_id))
        if not state.internal_qc_passed:
            raise ValueError(
                f"Задача '{task_id}' не может быть принята клиентом до прохождения внутреннего контроля качества (Q-02)."
            )
        if state.status == "escalated_to_founder":
            raise ValueError(
                f"Задача '{task_id}' уже эскалирована основателю (escalated_to_founder) и требует ручного разбора."
            )
        state.client_accepted = True
        state.status = "accepted"
        return state

    def register_client_return(self, task_id: str, comment: str) -> TaskAcceptanceState:
        if not comment or not comment.strip():
            raise ValueError("При возврате задачи клиентом комментарий обязателен (Q-02).")

        state = self._tasks.setdefault(task_id, TaskAcceptanceState(task_id=task_id))
        state.return_count += 1
        state.client_accepted = False
        state.return_history.append(
            TaskReturnRecord(
                iteration=state.return_count,
                comment=comment.strip(),
                timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            )
        )

        if state.return_count >= self.max_returns_before_escalation:
            state.status = "escalated_to_founder"
        else:
            state.status = "needs_revision"

        return state

    def get_task_state(self, task_id: str) -> TaskAcceptanceState:
        if task_id not in self._tasks:
            raise KeyError(f"Задача '{task_id}' не зарегистрирована в контролёре качества.")
        return self._tasks[task_id]


class RefusedUnverifiableTask(Exception):
    """Мотивированный отказ в старте разработки IT-задачи (IT-05)."""

    def __init__(self, message: str, missing_or_invalid_fields: Optional[List[str]] = None) -> None:
        super().__init__(message)
        self.reason = message
        self.missing_or_invalid_fields = missing_or_invalid_fields or []


@dataclass
class SecurityFinding:
    """Находка статического сканера безопасности сдаваемого IT-кода (IT-04)."""
    category: str
    severity: str
    description: str
    line_number: Optional[int] = None
    snippet: Optional[str] = None


@dataclass
class CodeSecurityReport:
    """Отчёт статического сканера безопасности IT-кода (IT-04)."""
    passed: bool
    findings: List[SecurityFinding] = field(default_factory=list)


@dataclass
class ITProjectPassport:
    """Паспорт IT-проекта (IT-04, IT-05)."""
    deliverable_description: Optional[str] = None
    verification_command_or_steps: Optional[Union[str, List[str]]] = None
    acceptance_criteria: Optional[Union[str, List[str]]] = None
    deadline_days: Optional[int] = None
    estimated_cost_usd: Optional[float] = None
    is_verifiable: bool = True

    REQUIRED_FIELDS: ClassVar[Tuple[str, ...]] = (
        "deliverable_description",
        "verification_command_or_steps",
        "acceptance_criteria",
        "deadline_days",
        "estimated_cost_usd",
    )

    SECRET_PATTERNS: ClassVar[List[Tuple[str, re.Pattern[str]]]] = [
        ("OpenAI / API Secret Key", re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b")),
        ("AWS Access Key ID", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
        ("GitHub Token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
        ("Telegram Bot Token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
        ("Private Key PEM Header", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
        (
            "Hardcoded Password / Secret Assignment",
            re.compile(
                r"(?:password|passwd|secret_key|api_key|access_token|private_key|jwt_secret)\s*=\s*['\"][^'\"]{6,}['\"]",
                re.IGNORECASE,
            ),
        ),
    ]

    DANGEROUS_CALL_PATTERNS: ClassVar[List[Tuple[str, re.Pattern[str]]]] = [
        ("Вызов eval()", re.compile(r"\beval\s*\(")),
        ("Вызов exec()", re.compile(r"\bexec\s*\(")),
        ("Небезопасная десериализация pickle.loads()", re.compile(r"\bpickle\.loads?\s*\(")),
        ("Небезопасный yaml.load() без SafeLoader", re.compile(r"\byaml\.load\s*\([^)]*(?!SafeLoader)\)")),
        ("Выполнение shell-команд через os.system()", re.compile(r"\bos\.system\s*\(")),
        (
            "Вызов subprocess с shell=True",
            re.compile(r"\bsubprocess\.(?:run|Popen|call|check_output)\s*\([^)]*shell\s*=\s*True", re.DOTALL),
        ),
    ]

    ROUTE_DEF_PATTERN: ClassVar[re.Pattern[str]] = re.compile(
        r"@(?:app|router|bp|api)\.(?:route|get|post|put|delete|patch)\s*\(\s*['\"]([^'\"]+)['\"]"
    )
    AUTH_INDICATORS: ClassVar[Tuple[str, ...]] = (
        "login_required",
        "jwt_required",
        "Depends(",
        "require_auth",
        "authenticated",
        "check_auth",
        "verify_token",
        "Authorization",
        "HTTPBearer",
        "OAuth2",
        "permission_classes",
        "IsAuthenticated",
        "current_user",
        "auth_required",
    )
    PUBLIC_ROUTE_WHITELIST: ClassVar[Tuple[str, ...]] = (
        "/health",
        "/ping",
        "/metrics",
        "/docs",
        "/openapi.json",
        "/login",
        "/public",
    )

    def validate_before_start(self) -> bool:
        invalid_fields: List[str] = []

        if not self.is_verifiable:
            invalid_fields.append("is_verifiable=False")

        if not isinstance(self.deliverable_description, str) or not self.deliverable_description.strip():
            invalid_fields.append("deliverable_description")

        if isinstance(self.verification_command_or_steps, str):
            if not self.verification_command_or_steps.strip():
                invalid_fields.append("verification_command_or_steps")
        elif isinstance(self.verification_command_or_steps, list):
            cleaned_steps = [str(s).strip() for s in self.verification_command_or_steps if str(s).strip()]
            if not cleaned_steps:
                invalid_fields.append("verification_command_or_steps")
        else:
            invalid_fields.append("verification_command_or_steps")

        if isinstance(self.acceptance_criteria, str):
            if not self.acceptance_criteria.strip():
                invalid_fields.append("acceptance_criteria")
        elif isinstance(self.acceptance_criteria, list):
            cleaned_criteria = [str(c).strip() for c in self.acceptance_criteria if str(c).strip()]
            if not cleaned_criteria:
                invalid_fields.append("acceptance_criteria")
        else:
            invalid_fields.append("acceptance_criteria")

        if (
            self.deadline_days is None
            or isinstance(self.deadline_days, bool)
            or not isinstance(self.deadline_days, int)
            or self.deadline_days <= 0
        ):
            invalid_fields.append("deadline_days")

        if (
            self.estimated_cost_usd is None
            or isinstance(self.estimated_cost_usd, bool)
            or not isinstance(self.estimated_cost_usd, (int, float))
            or float(self.estimated_cost_usd) < 0
        ):
            invalid_fields.append("estimated_cost_usd")

        if invalid_fields:
            raise RefusedUnverifiableTask(
                f"Отказ в старте IT-разработки (IT-05): задача не может быть проверена или паспорт проекта неполный. "
                f"Проблемные поля: {', '.join(invalid_fields)}.",
                missing_or_invalid_fields=invalid_fields,
            )

        return True

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ITProjectPassport":
        passport = cls(
            deliverable_description=data.get("deliverable_description"),
            verification_command_or_steps=data.get("verification_command_or_steps"),
            acceptance_criteria=data.get("acceptance_criteria"),
            deadline_days=data.get("deadline_days"),
            estimated_cost_usd=data.get("estimated_cost_usd"),
            is_verifiable=data.get("is_verifiable", True),
        )
        passport.validate_before_start()
        return passport

    @classmethod
    def scan_code_security(cls, code: str) -> CodeSecurityReport:
        findings: List[SecurityFinding] = []
        lines = code.splitlines()

        for idx, line in enumerate(lines, start=1):
            stripped = line.strip()
            if stripped.startswith("#"):
                continue

            for secret_name, pattern in cls.SECRET_PATTERNS:
                if pattern.search(line):
                    findings.append(
                        SecurityFinding(
                            category="leaked_secret",
                            severity="CRITICAL",
                            description=f"Обнаружен захардкоженный секрет или токен: {secret_name}",
                            line_number=idx,
                            snippet=stripped[:120],
                        )
                    )

            for call_name, pattern in cls.DANGEROUS_CALL_PATTERNS:
                if call_name == "Вызов subprocess с shell=True":
                    continue
                if pattern.search(line):
                    findings.append(
                        SecurityFinding(
                            category="dangerous_call",
                            severity="HIGH",
                            description=f"Обнаружен опасный вызов в коде: {call_name}",
                            line_number=idx,
                            snippet=stripped[:120],
                        )
                    )

        subproc_pattern = re.compile(
            r"\bsubprocess\.(?:run|Popen|call|check_output)\s*\([^)]*?shell\s*=\s*True",
            re.DOTALL,
        )
        for match in subproc_pattern.finditer(code):
            line_no = code[: match.start()].count("\n") + 1
            findings.append(
                SecurityFinding(
                    category="dangerous_call",
                    severity="HIGH",
                    description="Обнаружен опасный вызов в коде: subprocess с shell=True",
                    line_number=line_no,
                    snippet=match.group(0).splitlines()[0][:120],
                )
            )

        for match in cls.ROUTE_DEF_PATTERN.finditer(code):
            route_path = match.group(1)
            if any(route_path.startswith(pub) for pub in cls.PUBLIC_ROUTE_WHITELIST):
                continue

            start_pos = match.start()
            line_no = code[:start_pos].count("\n") + 1
            window_lines = lines[max(0, line_no - 3) : min(len(lines), line_no + 15)]
            window_text = "\n".join(window_lines)

            if "@public" in window_text:
                continue

            has_auth = any(indicator in window_text for indicator in cls.AUTH_INDICATORS)
            if not has_auth:
                findings.append(
                    SecurityFinding(
                        category="missing_auth",
                        severity="HIGH",
                        description=f"Эндпоинт '{route_path}' не содержит проверки аутентификации/авторизации.",
                        line_number=line_no,
                        snippet=lines[line_no - 1].strip()[:120],
                    )
                )

        return CodeSecurityReport(passed=(len(findings) == 0), findings=findings)


class BalanceMismatchError(ValueError):
    """Ошибка арифметического сальдо банковской выписки (DATA-01, FIN-01)."""
    pass


@dataclass
class BankOperation:
    """Операция из банковской выписки с обязательной привязкой к номеру строки файла (DATA-01)."""
    doc_number: str
    date: str
    amount: float
    direction: str
    payer_account: str
    recipient_account: str
    counterparty_inn: Optional[str]
    purpose: str
    source_line: int


@dataclass
class PrimaryDocument:
    """Первичный учётный документ (акт, накладная, УПД, счёт-фактура) для сверки (ACC-01)."""
    doc_id: str
    doc_number: str
    date: str
    amount: float
    direction: str
    counterparty_inn: Optional[str] = None
    description: str = ""


@dataclass
class ReconciliationDiscrepancy:
    """Расхождение между банковской выпиской и реестром первичных документов (ACC-01)."""
    discrepancy_type: str
    description: str
    operation: Optional[BankOperation] = None
    primary_document: Optional[PrimaryDocument] = None
    amount_diff: float = 0.0


@dataclass
class BankStatementResult:
    """Результат разбора банковской выписки и проверки арифметического сальдо."""
    account_number: str
    opening_balance: float
    total_income: float
    total_expense: float
    closing_balance: float
    calculated_closing_balance: float
    is_balanced: bool
    operations: List[BankOperation] = field(default_factory=list)


@dataclass
class ReconciliationReport:
    """Итоговый отчёт сверки банковской выписки со списком первичных документов (ACC-01)."""
    matched_count: int
    discrepancies: List[ReconciliationDiscrepancy] = field(default_factory=list)

    @property
    def is_clean(self) -> bool:
        return len(self.discrepancies) == 0


class BankStatementParser:
    """Детерминированный парсер банковской выписки (1CClientBankExchange и CSV) и модуль сверки с первичкой."""

    @staticmethod
    def _parse_amount(val: str) -> float:
        cleaned = val.strip().replace("\u00a0", "").replace(" ", "").replace(",", ".")
        return round(float(cleaned), 2)

    def verify_balance(
        self,
        opening_balance: float,
        total_income: float,
        total_expense: float,
        closing_balance: float,
        strict: bool = False,
        tolerance: float = 0.01,
    ) -> Tuple[bool, float]:
        calculated = round(opening_balance + total_income - total_expense, 2)
        is_ok = abs(calculated - round(closing_balance, 2)) <= tolerance
        if strict and not is_ok:
            raise BalanceMismatchError(
                f"Арифметическое сальдо не сходится: "
                f"{opening_balance:.2f} + {total_income:.2f} - {total_expense:.2f} = {calculated:.2f} != {closing_balance:.2f}"
            )
        return is_ok, calculated

    def parse_1c(self, content: str, strict_balance: bool = False) -> BankStatementResult:
        lines = content.splitlines()
        if not lines or "1CClientBankExchange" not in lines[0]:
            raise ValueError("Некорректный заголовок файла: ожидается формат 1CClientBankExchange.")

        account_number = ""
        opening_balance: Optional[float] = None
        closing_balance: Optional[float] = None
        declared_income: Optional[float] = None
        declared_expense: Optional[float] = None

        in_account_section = False
        in_doc_section = False
        current_doc: Dict[str, str] = {}
        current_doc_start_line: int = 1
        operations: List[BankOperation] = []

        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue

            if line.startswith("СекцияРасчСчет"):
                in_account_section = True
                continue
            if line.startswith("КонецРасчСчет"):
                in_account_section = False
                continue

            if line.startswith("СекцияДокумент"):
                in_doc_section = True
                current_doc = {}
                current_doc_start_line = line_no
                continue

            if line.startswith("КонецДокумента"):
                if in_doc_section and current_doc:
                    op = self._build_1c_operation(current_doc, current_doc_start_line, account_number)
                    operations.append(op)
                in_doc_section = False
                current_doc = {}
                continue

            if "=" in line:
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip()

                if in_account_section:
                    if key == "РасчСчет":
                        account_number = val
                    elif key == "НачальныйОстаток":
                        opening_balance = self._parse_amount(val)
                    elif key == "КонечныйОстаток":
                        closing_balance = self._parse_amount(val)
                    elif key == "ВсегоПоступило":
                        declared_income = self._parse_amount(val)
                    elif key == "ВсегоСписано":
                        declared_expense = self._parse_amount(val)
                elif in_doc_section:
                    current_doc[key] = val
                else:
                    if key == "РасчСчет" and not account_number:
                        account_number = val

        calc_income = round(sum(op.amount for op in operations if op.direction == "IN"), 2)
        calc_expense = round(sum(op.amount for op in operations if op.direction == "OUT"), 2)

        total_income = calc_income if operations or declared_income is None else declared_income
        total_expense = calc_expense if operations or declared_expense is None else declared_expense

        open_bal = opening_balance if opening_balance is not None else 0.0
        close_bal = (
            closing_balance
            if closing_balance is not None
            else round(open_bal + total_income - total_expense, 2)
        )

        income_matches = declared_income is None or abs(declared_income - calc_income) <= 0.01
        expense_matches = declared_expense is None or abs(declared_expense - calc_expense) <= 0.01

        is_balanced, calculated_closing = self.verify_balance(
            opening_balance=open_bal,
            total_income=calc_income,
            total_expense=calc_expense,
            closing_balance=close_bal,
            strict=strict_balance,
        )
        if not (income_matches and expense_matches):
            is_balanced = False
            if strict_balance:
                raise BalanceMismatchError("Сумма операций не совпадает с заголовком ВсегоПоступило/ВсегоСписано.")

        return BankStatementResult(
            account_number=account_number,
            opening_balance=open_bal,
            total_income=calc_income,
            total_expense=calc_expense,
            closing_balance=close_bal,
            calculated_closing_balance=calculated_closing,
            is_balanced=is_balanced,
            operations=operations,
        )

    def _build_1c_operation(
        self, doc: Dict[str, str], source_line: int, our_account: str
    ) -> BankOperation:
        doc_number = doc.get("Номер", "")
        amount = self._parse_amount(doc.get("Сумма", "0"))
        payer_acc = doc.get("ПлательщикСчет") or doc.get("ПлательщикРасчСчет", "")
        recip_acc = doc.get("ПолучательСчет") or doc.get("ПолучательРасчСчет", "")
        payer_inn = doc.get("ПлательщикИНН")
        recip_inn = doc.get("ПолучательИНН")
        purpose = doc.get("НазначениеПлатежа", "")

        if our_account and recip_acc == our_account and payer_acc != our_account:
            direction = "IN"
            date = doc.get("ДатаПоступило") or doc.get("Дата", "")
            counterparty_inn = payer_inn
        elif our_account and payer_acc == our_account:
            direction = "OUT"
            date = doc.get("ДатаСписано") or doc.get("Дата", "")
            counterparty_inn = recip_inn
        elif "ДатаПоступило" in doc and doc["ДатаПоступило"]:
            direction = "IN"
            date = doc.get("ДатаПоступило") or doc.get("Дата", "")
            counterparty_inn = payer_inn
        else:
            direction = "OUT"
            date = doc.get("ДатаСписано") or doc.get("Дата", "")
            counterparty_inn = recip_inn

        return BankOperation(
            doc_number=doc_number,
            date=date,
            amount=amount,
            direction=direction,
            payer_account=payer_acc,
            recipient_account=recip_acc,
            counterparty_inn=counterparty_inn,
            purpose=purpose,
            source_line=source_line,
        )

    def parse_csv(
        self,
        csv_content: str,
        opening_balance: float = 0.0,
        closing_balance: Optional[float] = None,
        account_number: str = "",
        delimiter: str = ",",
        strict_balance: bool = False,
    ) -> BankStatementResult:
        stream = io.StringIO(csv_content)
        reader = csv.DictReader(stream, delimiter=delimiter)
        operations: List[BankOperation] = []

        for row in reader:
            line_no = reader.line_num
            norm_row = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
            if not any(norm_row.values()):
                continue

            doc_number = (
                norm_row.get("doc_number")
                or norm_row.get("Номер")
                or norm_row.get("number")
                or ""
            )
            date = norm_row.get("date") or norm_row.get("Дата") or ""
            payer_acc = (
                norm_row.get("payer_account")
                or norm_row.get("ПлательщикСчет")
                or ""
            )
            recip_acc = (
                norm_row.get("recipient_account")
                or norm_row.get("ПолучательСчет")
                or ""
            )
            counterparty_inn = (
                norm_row.get("counterparty_inn")
                or norm_row.get("ИНН")
                or norm_row.get("КонтрагентИНН")
                or None
            )
            purpose = (
                norm_row.get("purpose")
                or norm_row.get("НазначениеПлатежа")
                or norm_row.get("description")
                or ""
            )

            raw_dir = (
                norm_row.get("direction")
                or norm_row.get("Направление")
                or norm_row.get("Тип")
                or ""
            ).upper()

            if "credit" in norm_row or "Приход" in norm_row:
                credit_val = norm_row.get("credit") or norm_row.get("Приход") or "0"
                debit_val = norm_row.get("debit") or norm_row.get("Расход") or "0"
                c_amt = self._parse_amount(credit_val) if credit_val else 0.0
                d_amt = self._parse_amount(debit_val) if debit_val else 0.0
                if c_amt > 0:
                    amount = c_amt
                    direction = "IN"
                else:
                    amount = d_amt
                    direction = "OUT"
            else:
                raw_amount = norm_row.get("amount") or norm_row.get("Сумма") or "0"
                parsed_amount = self._parse_amount(raw_amount)
                if raw_dir in ("IN", "INCOME", "CREDIT", "ПРИХОД", "ПОСТУПЛЕНИЕ", "+"):
                    direction = "IN"
                    amount = abs(parsed_amount)
                elif raw_dir in ("OUT", "EXPENSE", "DEBIT", "РАСХОД", "СПИСАНИЕ", "-"):
                    direction = "OUT"
                    amount = abs(parsed_amount)
                elif parsed_amount < 0:
                    direction = "OUT"
                    amount = abs(parsed_amount)
                else:
                    direction = "IN"
                    amount = abs(parsed_amount)

            operations.append(
                BankOperation(
                    doc_number=doc_number,
                    date=date,
                    amount=amount,
                    direction=direction,
                    payer_account=payer_acc,
                    recipient_account=recip_acc,
                    counterparty_inn=counterparty_inn,
                    purpose=purpose,
                    source_line=line_no,
                )
            )

        total_income = round(sum(op.amount for op in operations if op.direction == "IN"), 2)
        total_expense = round(sum(op.amount for op in operations if op.direction == "OUT"), 2)
        expected_close = (
            closing_balance
            if closing_balance is not None
            else round(opening_balance + total_income - total_expense, 2)
        )

        is_balanced, calculated_closing = self.verify_balance(
            opening_balance=opening_balance,
            total_income=total_income,
            total_expense=total_expense,
            closing_balance=expected_close,
            strict=strict_balance,
        )

        return BankStatementResult(
            account_number=account_number,
            opening_balance=opening_balance,
            total_income=total_income,
            total_expense=total_expense,
            closing_balance=expected_close,
            calculated_closing_balance=calculated_closing,
            is_balanced=is_balanced,
            operations=operations,
        )

    def reconcile_with_primary_docs(
        self,
        statement: BankStatementResult,
        primary_docs: List[PrimaryDocument],
        amount_tolerance: float = 0.01,
    ) -> ReconciliationReport:
        discrepancies: List[ReconciliationDiscrepancy] = []
        matched_doc_indices: set[int] = set()
        matched_count = 0

        for op in statement.operations:
            matched_idx: Optional[int] = None
            amount_mismatch_idx: Optional[int] = None

            for idx, doc in enumerate(primary_docs):
                if idx in matched_doc_indices:
                    continue
                if doc.direction != op.direction:
                    continue

                same_doc_num = bool(op.doc_number and doc.doc_number and op.doc_number == doc.doc_number)
                doc_num_in_purpose = bool(doc.doc_number and doc.doc_number in op.purpose)
                same_inn = bool(
                    op.counterparty_inn
                    and doc.counterparty_inn
                    and op.counterparty_inn == doc.counterparty_inn
                )

                if (same_doc_num or doc_num_in_purpose or same_inn) and abs(op.amount - doc.amount) <= amount_tolerance:
                    matched_idx = idx
                    break

                if (same_doc_num or doc_num_in_purpose) and abs(op.amount - doc.amount) > amount_tolerance:
                    amount_mismatch_idx = idx

            if matched_idx is not None:
                matched_doc_indices.add(matched_idx)
                matched_count += 1
            elif amount_mismatch_idx is not None:
                matched_doc_indices.add(amount_mismatch_idx)
                doc = primary_docs[amount_mismatch_idx]
                diff = round(op.amount - doc.amount, 2)
                discrepancies.append(
                    ReconciliationDiscrepancy(
                        discrepancy_type="amount_mismatch",
                        description=(
                            f"Расхождение суммы по документу №{doc.doc_number} (строка выписки {op.source_line}): "
                            f"в банке {op.amount:.2f}, в первичном документе {doc.amount:.2f} (разница {diff:+.2f})."
                        ),
                        operation=op,
                        primary_document=doc,
                        amount_diff=diff,
                    )
                )
            else:
                discrepancies.append(
                    ReconciliationDiscrepancy(
                        discrepancy_type="missing_primary_doc",
                        description=(
                            f"Отсутствует первичный документ для банковской операции №{op.doc_number} "
                            f"от {op.date} на сумму {op.amount:.2f} (строка файла {op.source_line})."
                        ),
                        operation=op,
                        primary_document=None,
                        amount_diff=op.amount,
                    )
                )

        for idx, doc in enumerate(primary_docs):
            if idx not in matched_doc_indices:
                discrepancies.append(
                    ReconciliationDiscrepancy(
                        discrepancy_type="unpaid_primary_doc",
                        description=(
                            f"Первичный документ '{doc.doc_id}' (№{doc.doc_number} от {doc.date} на сумму {doc.amount:.2f}) "
                            f"не имеет соответствующей операции в банковской выписке."
                        ),
                        operation=None,
                        primary_document=doc,
                        amount_diff=-doc.amount,
                    )
                )

        return ReconciliationReport(
            matched_count=matched_count,
            discrepancies=discrepancies,
        )
