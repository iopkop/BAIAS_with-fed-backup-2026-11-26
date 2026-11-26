"""BAIAS Core Platform Module (v1.3, Stage 1).

Strictly implements BAIAS Platform Specification v1.3 requirements:
1. Application operation modes (APP-01, APP-03): Mode (A_STARTUP, B_AUDIT,
   C_SOFTWARE, ASSISTANT_CYCLE) with descriptions and mode switching without
   losing departments, company profile, or artifacts.
2. Immutable request card (APP-02): RequestCard preserving client's exact text
   (verbatim_text) and blocking overwrite without explicit client consent.
3. Three-layer company memory in SQLite (CORE-06, DATA-02, FIN-03, DEL-03):
   - Layer 1: CompanyFact with verified_by_user enforcement
     (UnverifiedProfileChangeError) and explain_fact(fact_id).
   - Layer 2: ArtifactRecord linked to company, department, and task, with
     is_demo flag (DEL-03).
   - Layer 3: DecisionRecord storing client decisions with date and author.
4. Guiding Questions Registry (OQ-3): Structure and answer validator for 4
   departments (development: D-1..D-5, finance: F-1..F-5, accounting: A-1..A-4,
   it: I-1..I-4).
5. CEO <-> Department Gateway (DepartmentGateway, CORE-01..04, CORE-07):
   - Deliverable acceptance only with a valid DepartmentAcceptanceAct
     (verbatim_task, interpreted_task, steps_taken, data_sources_used,
     checks_passed, limitations_and_unchecked, verdict, next_recipient).
   - Agent Declaration Registry (CORE-03): declare_agent before spawning.
   - Agent Threshold Control (CORE-02): max_agents_without_approval raises
     HumanApprovalRequiredError unless explicitly approved.
   - Cross-Department Joint Task (CORE-04): lead_department and collection of
     reports from participant_departments.
   - DemoDepartmentStub for testing CORE-01 end-to-end.
6. Subscription Constructor Calculator (MON-01, MON-02):
   - Departments: development (3900 RUB), it (4900 RUB), finance (3900 RUB),
     accounting (4900 RUB); server rental (from 2500 RUB);
   - Bundle discounts on department total: 2 depts -10%, 3 depts -15%,
     4+ depts -25%.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
import hashlib
import json
import sqlite3
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple


def _utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _sha256_text(text: str) -> str:
    """Compute SHA-256 hex digest of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class BaiasError(Exception):
    """Base exception for BAIAS core errors."""


class RequestOverwriteForbiddenError(BaiasError):
    """Raised when attempting to overwrite RequestCard verbatim_text without explicit consent (APP-02)."""


class UnverifiedProfileChangeError(BaiasError):
    """Raised when adding or modifying a CompanyFact without verified_by_user=True (CORE-06)."""


class FactNotFoundError(BaiasError):
    """Raised when a requested CompanyFact is not found in memory."""


class AcceptanceActValidationError(BaiasError):
    """Raised when DepartmentAcceptanceAct is missing or has empty mandatory blocks (CORE-07)."""


class UndeclaredAgentError(BaiasError):
    """Raised when an agent is spawned/used without prior declaration in registry (CORE-03)."""


class HumanApprovalRequiredError(BaiasError):
    """Raised when task agent count exceeds max_agents_without_approval without human approval (CORE-02)."""


class GuidingQuestionsValidationError(BaiasError):
    """Raised when guiding question answers fail validation (OQ-3)."""


class SubscriptionConfigError(BaiasError):
    """Raised when invalid department or server rental configuration is passed (MON-01, MON-02)."""


class Mode(str, Enum):
    """Application operation modes (APP-01)."""

    A_STARTUP = "A_STARTUP"
    B_AUDIT = "B_AUDIT"
    C_SOFTWARE = "C_SOFTWARE"
    ASSISTANT_CYCLE = "ASSISTANT_CYCLE"

    @property
    def title(self) -> str:
        titles = {
            Mode.A_STARTUP: "Сценарий A: Запуск нового бизнеса / проекта с нуля",
            Mode.B_AUDIT: "Сценарий B: Аудит и диагностика действующего бизнеса",
            Mode.C_SOFTWARE: "Сценарий C: Разработка и внедрение ПО / автоматизации",
            Mode.ASSISTANT_CYCLE: "Цикл бизнес-ассистента: Постоянное сопровождение",
        }
        return titles[self]

    @property
    def description(self) -> str:
        descriptions = {
            Mode.A_STARTUP: (
                "Формирование концепции, расчёт финансовой модели, выбор налогового "
                "режима и ИТ-контура для запуска нового направления или компании."
            ),
            Mode.B_AUDIT: (
                "Комплексный аудит текущей деятельности компании: финансы, бухучёт, "
                "процессы развития и ИТ-инфраструктура с выявлением узких мест."
            ),
            Mode.C_SOFTWARE: (
                "Проектирование, разработка, тестирование и внедрение программного "
                "обеспечения и интеграций под задачи бизнеса."
            ),
            Mode.ASSISTANT_CYCLE: (
                "Регулярный операционный цикл управления компанией с сохранением "
                "контекста, контролем поручений отделов и мониторингом показателей."
            ),
        }
        return descriptions[self]


MODE_DESCRIPTIONS: Dict[Mode, str] = {m: m.description for m in Mode}


@dataclass(frozen=True)
class RequestCard:
    """Immutable client request card storing exact client phrasing (APP-02)."""

    request_id: str
    company_id: str
    verbatim_text: str
    created_at: str = field(default_factory=_utc_now_iso)
    content_hash: str = field(init=False)
    version: int = 1
    previous_verbatim_text: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.verbatim_text, str) or not self.verbatim_text.strip():
            raise ValueError("verbatim_text must be a non-empty string.")
        object.__setattr__(self, "content_hash", _sha256_text(self.verbatim_text))

    def verify_integrity(self) -> bool:
        """Verify that verbatim_text matches its SHA-256 content_hash."""
        return _sha256_text(self.verbatim_text) == self.content_hash

    def update_verbatim(
        self,
        new_verbatim_text: str,
        *,
        client_explicit_consent: bool = False,
    ) -> "RequestCard":
        """Create a new version of RequestCard only if client_explicit_consent=True (APP-02)."""
        if not client_explicit_consent:
            raise RequestOverwriteForbiddenError(
                "Перезапись исходного текста запроса (verbatim_text) запрещена "
                "без явного флага согласия клиента (client_explicit_consent=True)."
            )
        if not isinstance(new_verbatim_text, str) or not new_verbatim_text.strip():
            raise ValueError("new_verbatim_text must be a non-empty string.")
        return RequestCard(
            request_id=self.request_id,
            company_id=self.company_id,
            verbatim_text=new_verbatim_text,
            created_at=_utc_now_iso(),
            version=self.version + 1,
            previous_verbatim_text=self.verbatim_text,
        )


@dataclass(frozen=True)
class CompanyFact:
    """Layer 1: Verified company fact / metric with mandatory provenance (CORE-06, DATA-02)."""

    fact_id: str
    category: str
    label: str
    value: Any
    unit: str
    period: str
    source_type: str
    source_ref: str
    snapshot_date: str
    verified_by_user: bool
    company_id: str = "default_company"

    def __post_init__(self) -> None:
        mandatory_str_fields = {
            "fact_id": self.fact_id,
            "category": self.category,
            "label": self.label,
            "unit": self.unit,
            "period": self.period,
            "source_type": self.source_type,
            "source_ref": self.source_ref,
            "snapshot_date": self.snapshot_date,
        }
        for name, val in mandatory_str_fields.items():
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"CompanyFact field '{name}' must be a non-empty string.")
        if self.value is None or (isinstance(self.value, str) and not self.value.strip()):
            raise ValueError("CompanyFact field 'value' must not be empty or None.")
        if not isinstance(self.verified_by_user, bool):
            raise ValueError("CompanyFact field 'verified_by_user' must be a boolean.")


@dataclass(frozen=True)
class ArtifactRecord:
    """Layer 2: Department deliverable artifact record with demo marker (DEL-03)."""

    artifact_id: str
    company_id: str
    department_id: str
    task_id: str
    title: str
    content: str
    artifact_type: str = "report"
    is_demo: bool = False
    created_at: str = field(default_factory=_utc_now_iso)

    def __post_init__(self) -> None:
        for name, val in (
            ("artifact_id", self.artifact_id),
            ("company_id", self.company_id),
            ("department_id", self.department_id),
            ("task_id", self.task_id),
            ("title", self.title),
            ("content", self.content),
        ):
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"ArtifactRecord field '{name}' must be a non-empty string.")
        if not isinstance(self.is_demo, bool):
            raise ValueError("ArtifactRecord field 'is_demo' must be a boolean.")


@dataclass(frozen=True)
class DecisionRecord:
    """Layer 3: Client decision record with date and author."""

    decision_id: str
    company_id: str
    title: str
    decision_text: str
    author: str
    decided_at: str = field(default_factory=_utc_now_iso)
    related_task_id: Optional[str] = None

    def __post_init__(self) -> None:
        for name, val in (
            ("decision_id", self.decision_id),
            ("company_id", self.company_id),
            ("title", self.title),
            ("decision_text", self.decision_text),
            ("author", self.author),
            ("decided_at", self.decided_at),
        ):
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"DecisionRecord field '{name}' must be a non-empty string.")


@dataclass(frozen=True)
class GuidingQuestion:
    """Single guiding question for a department (OQ-3)."""

    code: str
    department_id: str
    question_text: str
    expected_hint: str
    required: bool = True


GUIDING_QUESTIONS_REGISTRY: Dict[str, Tuple[GuidingQuestion, ...]] = {
    "development": (
        GuidingQuestion(
            code="D-1",
            department_id="development",
            question_text="Какова ключевая цель роста или запуска на ближайшие 6–12 месяцев?",
            expected_hint="Целевой показатель выручки, доли рынка или запуска продукта",
        ),
        GuidingQuestion(
            code="D-2",
            department_id="development",
            question_text="Кто является основным целевым сегментом клиентов (B2B/B2C, чек, география)?",
            expected_hint="Описание сегмента, географии и среднего чека",
        ),
        GuidingQuestion(
            code="D-3",
            department_id="development",
            question_text="Какие основные каналы привлечения и продаж используются или планируются?",
            expected_hint="Перечень каналов продаж и маркетинга",
        ),
        GuidingQuestion(
            code="D-4",
            department_id="development",
            question_text="В чём ключевое ценностное предложение и отличие от конкурентов?",
            expected_hint="УТП и основные конкуренты",
        ),
        GuidingQuestion(
            code="D-5",
            department_id="development",
            question_text="Какие ключевые ограничения по ресурсам, срокам или команде существуют сейчас?",
            expected_hint="Лимиты бюджета, сроков и кадровых ресурсов",
        ),
    ),
    "finance": (
        GuidingQuestion(
            code="F-1",
            department_id="finance",
            question_text="Какова текущая среднемесячная выручка и операционная маржинальность?",
            expected_hint="Выручка в руб./мес. и рентабельность (%)",
        ),
        GuidingQuestion(
            code="F-2",
            department_id="finance",
            question_text="Какова структура постоянных (OPEX) и переменных расходов компании?",
            expected_hint="Основные статьи постоянных и переменных затрат",
        ),
        GuidingQuestion(
            code="F-3",
            department_id="finance",
            question_text="Есть ли кассовые разрывы, сезонность или отсрочки платежей (дебиторка/кредиторка)?",
            expected_hint="Параметры оборотного капитала и платёжного календаря",
        ),
        GuidingQuestion(
            code="F-4",
            department_id="finance",
            question_text="Каков доступный инвестиционный бюджет или долговая нагрузка (кредиты, займы)?",
            expected_hint="Сумма свободных средств и график обязательств",
        ),
        GuidingQuestion(
            code="F-5",
            department_id="finance",
            question_text="Какой горизонт финансового планирования и целевой срок окупаемости (ROI/Payback)?",
            expected_hint="Горизонт в месяцах и целевая окупаемость",
        ),
    ),
    "accounting": (
        GuidingQuestion(
            code="A-1",
            department_id="accounting",
            question_text="Какая организационно-правовая форма (ИП, ООО) и система налогообложения применяются?",
            expected_hint="Например: ООО на УСН 15%, ИП на УСН 6%, ОСНО, АУСН",
        ),
        GuidingQuestion(
            code="A-2",
            department_id="accounting",
            question_text="Какова штатная численность сотрудников и формат оформления (ТК РФ, ГПХ, самозанятые)?",
            expected_hint="Количество сотрудников и типы договоров",
        ),
        GuidingQuestion(
            code="A-3",
            department_id="accounting",
            question_text="Есть ли особенности учёта: ВЭД, НДС, маркировка, лицензии, прослеживаемость товаров?",
            expected_hint="Специфические контуры налогового и бухучёта",
        ),
        GuidingQuestion(
            code="A-4",
            department_id="accounting",
            question_text="В какой учётной системе ведётся бухгалтерия и есть ли открытые требования ФНС?",
            expected_hint="Версия 1С/сервиса и статус сверки с бюджетом",
        ),
    ),
    "it": (
        GuidingQuestion(
            code="I-1",
            department_id="it",
            question_text="Какие ключевые ИТ-системы используются сейчас (CRM, ERP, 1С, сайт, мессенджеры)?",
            expected_hint="Текущий стек систем и сервисов",
        ),
        GuidingQuestion(
            code="I-2",
            department_id="it",
            question_text="Какие ручные операции или разрывы интеграций отнимают больше всего времени?",
            expected_hint="Узкие места в передаче данных и автоматизации",
        ),
        GuidingQuestion(
            code="I-3",
            department_id="it",
            question_text="Каковы требования к размещению данных, безопасности (152-ФЗ) и отказоустойчивости?",
            expected_hint="Облако РФ / собственный контур, резервное копирование, доступы",
        ),
        GuidingQuestion(
            code="I-4",
            department_id="it",
            question_text="Есть ли собственная ИТ-команда или подрядчики для поддержки и разработки?",
            expected_hint="Наличие штатных разработчиков/администраторов или аутсорса",
        ),
    ),
}


@dataclass(frozen=True)
class GuidingValidationResult:
    """Validation result for guiding questions of a department (OQ-3)."""

    department_id: str
    is_valid: bool
    expected_codes: Tuple[str, ...]
    answered_codes: Tuple[str, ...]
    missing_codes: Tuple[str, ...]
    empty_codes: Tuple[str, ...]
    unknown_codes: Tuple[str, ...]


class GuidingQuestionsRegistry:
    """Registry and answer validator for guiding questions across 4 departments (OQ-3)."""

    def __init__(
        self,
        registry: Optional[Dict[str, Tuple[GuidingQuestion, ...]]] = None,
    ) -> None:
        self._registry: Dict[str, Tuple[GuidingQuestion, ...]] = dict(
            registry or GUIDING_QUESTIONS_REGISTRY
        )

    def list_departments(self) -> List[str]:
        return list(self._registry.keys())

    def get_questions(self, department_id: str) -> Tuple[GuidingQuestion, ...]:
        if department_id not in self._registry:
            raise KeyError(f"Unknown department_id '{department_id}'.")
        return self._registry[department_id]

    def get_question_codes(self, department_id: str) -> Tuple[str, ...]:
        return tuple(q.code for q in self.get_questions(department_id))

    def validate_answers(
        self,
        department_id: str,
        answers: Dict[str, str],
        *,
        strict: bool = False,
    ) -> GuidingValidationResult:
        """Validate answers mapping {question_code: answer_text} for a department."""
        questions = self.get_questions(department_id)
        expected_codes = tuple(q.code for q in questions)
        required_codes = {q.code for q in questions if q.required}

        missing: List[str] = []
        empty: List[str] = []
        answered: List[str] = []

        for code in expected_codes:
            if code not in answers:
                if code in required_codes:
                    missing.append(code)
            else:
                val = answers[code]
                if not isinstance(val, str) or not val.strip():
                    empty.append(code)
                else:
                    answered.append(code)

        unknown = tuple(sorted(set(answers.keys()) - set(expected_codes)))
        is_valid = (len(missing) == 0) and (len(empty) == 0) and (len(unknown) == 0)

        result = GuidingValidationResult(
            department_id=department_id,
            is_valid=is_valid,
            expected_codes=expected_codes,
            answered_codes=tuple(answered),
            missing_codes=tuple(missing),
            empty_codes=tuple(empty),
            unknown_codes=unknown,
        )

        if strict and not result.is_valid:
            raise GuidingQuestionsValidationError(
                f"Invalid answers for department '{department_id}': "
                f"missing={result.missing_codes}, empty={result.empty_codes}, "
                f"unknown={result.unknown_codes}"
            )
        return result


@dataclass(frozen=True)
class DepartmentAcceptanceAct:
    """Mandatory Acceptance Act required for submitting any department result (CORE-07)."""

    verbatim_task: str
    interpreted_task: str
    steps_taken: Sequence[str]
    data_sources_used: Sequence[str]
    checks_passed: Sequence[str]
    limitations_and_unchecked: Sequence[str]
    verdict: str
    next_recipient: str

    MANDATORY_FIELDS: Tuple[str, ...] = (
        "verbatim_task",
        "interpreted_task",
        "steps_taken",
        "data_sources_used",
        "checks_passed",
        "limitations_and_unchecked",
        "verdict",
        "next_recipient",
    )

    def validate(self) -> None:
        """Validate that all mandatory blocks of the Acceptance Act are populated (CORE-07)."""
        for str_field in ("verbatim_task", "interpreted_task", "verdict", "next_recipient"):
            value = getattr(self, str_field, None)
            if not isinstance(value, str) or not value.strip():
                raise AcceptanceActValidationError(
                    f"Обязательный блок акта приёмки '{str_field}' пуст или отсутствует."
                )

        for seq_field in (
            "steps_taken",
            "data_sources_used",
            "checks_passed",
            "limitations_and_unchecked",
        ):
            seq_val = getattr(self, seq_field, None)
            if isinstance(seq_val, str):
                if not seq_val.strip():
                    raise AcceptanceActValidationError(
                        f"Обязательный блок акта приёмки '{seq_field}' не может быть пустым."
                    )
            elif isinstance(seq_val, Sequence):
                if len(seq_val) == 0:
                    raise AcceptanceActValidationError(
                        f"Обязательный список акта приёмки '{seq_field}' не может быть пустым."
                    )
                if any(not isinstance(item, str) or not item.strip() for item in seq_val):
                    raise AcceptanceActValidationError(
                        f"Все элементы блока '{seq_field}' должны быть непустыми строками."
                    )
            else:
                raise AcceptanceActValidationError(
                    f"Обязательный блок акта приёмки '{seq_field}' имеет неверный тип."
                )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "verbatim_task": self.verbatim_task,
            "interpreted_task": self.interpreted_task,
            "steps_taken": list(self.steps_taken)
            if not isinstance(self.steps_taken, str)
            else [self.steps_taken],
            "data_sources_used": list(self.data_sources_used)
            if not isinstance(self.data_sources_used, str)
            else [self.data_sources_used],
            "checks_passed": list(self.checks_passed)
            if not isinstance(self.checks_passed, str)
            else [self.checks_passed],
            "limitations_and_unchecked": list(self.limitations_and_unchecked)
            if not isinstance(self.limitations_and_unchecked, str)
            else [self.limitations_and_unchecked],
            "verdict": self.verdict,
            "next_recipient": self.next_recipient,
        }


@dataclass(frozen=True)
class AgentDeclaration:
    """Record of an agent declared before creation (CORE-03)."""

    declaration_id: str
    task_id: str
    department_id: str
    agent_role: str
    purpose: str
    estimated_cost_usd: float
    declared_at: str = field(default_factory=_utc_now_iso)
    spawned: bool = False


@dataclass(frozen=True)
class DepartmentSubmission:
    """Accepted submission from a department through DepartmentGateway (CORE-01, CORE-07)."""

    submission_id: str
    task_id: str
    company_id: str
    department_id: str
    artifact: ArtifactRecord
    acceptance_act: DepartmentAcceptanceAct
    submitted_at: str = field(default_factory=_utc_now_iso)


@dataclass
class JointTaskRecord:
    """Cross-department collaborative task record (CORE-04)."""

    task_id: str
    company_id: str
    verbatim_task: str
    lead_department: str
    participant_departments: Tuple[str, ...]
    participant_reports: Dict[str, DepartmentSubmission] = field(default_factory=dict)
    consolidated_submission: Optional[DepartmentSubmission] = None
    created_at: str = field(default_factory=_utc_now_iso)

    @property
    def is_ready_for_consolidation(self) -> bool:
        """Return True if all participant departments have submitted their reports."""
        return all(dep in self.participant_reports for dep in self.participant_departments)


class BaiasDatabase:
    """SQLite persistence layer for companies, modes, request cards, and 3-layer memory."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON;")
        self._init_schema()

    @property
    def connection(self) -> sqlite3.Connection:
        return self._conn

    def close(self) -> None:
        self._conn.close()

    def _init_schema(self) -> None:
        cur = self._conn.cursor()
        cur.executescript(
            """
            CREATE TABLE IF NOT EXISTS companies (
                company_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                current_mode TEXT NOT NULL,
                active_departments_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS mode_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                company_id TEXT NOT NULL,
                old_mode TEXT,
                new_mode TEXT NOT NULL,
                changed_at TEXT NOT NULL,
                FOREIGN KEY (company_id) REFERENCES companies(company_id)
            );

            CREATE TABLE IF NOT EXISTS request_cards (
                request_id TEXT PRIMARY KEY,
                company_id TEXT NOT NULL,
                verbatim_text TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                version INTEGER NOT NULL,
                previous_verbatim_text TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (company_id) REFERENCES companies(company_id)
            );

            CREATE TABLE IF NOT EXISTS company_facts (
                fact_id TEXT PRIMARY KEY,
                company_id TEXT NOT NULL,
                category TEXT NOT NULL,
                label TEXT NOT NULL,
                value_json TEXT NOT NULL,
                unit TEXT NOT NULL,
                period TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                snapshot_date TEXT NOT NULL,
                verified_by_user INTEGER NOT NULL CHECK (verified_by_user = 1),
                FOREIGN KEY (company_id) REFERENCES companies(company_id)
            );

            CREATE TABLE IF NOT EXISTS artifacts (
                artifact_id TEXT PRIMARY KEY,
                company_id TEXT NOT NULL,
                department_id TEXT NOT NULL,
                task_id TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                artifact_type TEXT NOT NULL,
                is_demo INTEGER NOT NULL CHECK (is_demo IN (0, 1)),
                created_at TEXT NOT NULL,
                FOREIGN KEY (company_id) REFERENCES companies(company_id)
            );

            CREATE TABLE IF NOT EXISTS decisions (
                decision_id TEXT PRIMARY KEY,
                company_id TEXT NOT NULL,
                title TEXT NOT NULL,
                decision_text TEXT NOT NULL,
                author TEXT NOT NULL,
                decided_at TEXT NOT NULL,
                related_task_id TEXT,
                FOREIGN KEY (company_id) REFERENCES companies(company_id)
            );

            CREATE TABLE IF NOT EXISTS agent_declarations (
                declaration_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                department_id TEXT NOT NULL,
                agent_role TEXT NOT NULL,
                purpose TEXT NOT NULL,
                estimated_cost_usd REAL NOT NULL,
                declared_at TEXT NOT NULL,
                spawned INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS department_submissions (
                submission_id TEXT PRIMARY KEY,
                task_id TEXT NOT NULL,
                company_id TEXT NOT NULL,
                department_id TEXT NOT NULL,
                artifact_id TEXT NOT NULL,
                acceptance_act_json TEXT NOT NULL,
                submitted_at TEXT NOT NULL,
                FOREIGN KEY (artifact_id) REFERENCES artifacts(artifact_id)
            );
            """
        )
        self._conn.commit()

    def ensure_company(
        self,
        company_id: str,
        name: str = "BAIAS Client Company",
        initial_mode: Mode = Mode.A_STARTUP,
        departments: Optional[Sequence[str]] = None,
    ) -> None:
        now = _utc_now_iso()
        depts = list(departments) if departments is not None else ["development", "finance", "accounting", "it"]
        row = self._conn.execute(
            "SELECT company_id FROM companies WHERE company_id = ?", (company_id,)
        ).fetchone()
        if row is None:
            self._conn.execute(
                """
                INSERT INTO companies (
                    company_id, name, current_mode, active_departments_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (company_id, name, initial_mode.value, json.dumps(depts, ensure_ascii=False), now, now),
            )
            self._conn.execute(
                """
                INSERT INTO mode_history (company_id, old_mode, new_mode, changed_at)
                VALUES (?, ?, ?, ?)
                """,
                (company_id, None, initial_mode.value, now),
            )
            self._conn.commit()

    def get_company_mode(self, company_id: str) -> Mode:
        row = self._conn.execute(
            "SELECT current_mode FROM companies WHERE company_id = ?", (company_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"Company '{company_id}' does not exist.")
        return Mode(row["current_mode"])

    def get_active_departments(self, company_id: str) -> List[str]:
        row = self._conn.execute(
            "SELECT active_departments_json FROM companies WHERE company_id = ?",
            (company_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"Company '{company_id}' does not exist.")
        return list(json.loads(row["active_departments_json"]))

    def set_active_departments(self, company_id: str, departments: Sequence[str]) -> None:
        self.ensure_company(company_id)
        now = _utc_now_iso()
        self._conn.execute(
            "UPDATE companies SET active_departments_json = ?, updated_at = ? WHERE company_id = ?",
            (json.dumps(list(departments), ensure_ascii=False), now, company_id),
        )
        self._conn.commit()

    def switch_mode(self, company_id: str, new_mode: Mode) -> Mode:
        """Switch company mode without losing departments, profile facts, or artifacts (APP-03)."""
        if not isinstance(new_mode, Mode):
            new_mode = Mode(new_mode)
        self.ensure_company(company_id)
        old_mode = self.get_company_mode(company_id)
        now = _utc_now_iso()
        self._conn.execute(
            "UPDATE companies SET current_mode = ?, updated_at = ? WHERE company_id = ?",
            (new_mode.value, now, company_id),
        )
        self._conn.execute(
            """
            INSERT INTO mode_history (company_id, old_mode, new_mode, changed_at)
            VALUES (?, ?, ?, ?)
            """,
            (company_id, old_mode.value, new_mode.value, now),
        )
        self._conn.commit()
        return new_mode

    def get_mode_history(self, company_id: str) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT old_mode, new_mode, changed_at FROM mode_history WHERE company_id = ? ORDER BY id ASC",
            (company_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def save_request_card(
        self,
        card: RequestCard,
        *,
        client_explicit_consent: bool = False,
    ) -> RequestCard:
        """Save RequestCard to SQLite, blocking overwrites unless client_explicit_consent=True."""
        self.ensure_company(card.company_id)
        existing = self._conn.execute(
            "SELECT verbatim_text, version FROM request_cards WHERE request_id = ?",
            (card.request_id,),
        ).fetchone()
        if existing is not None:
            if not client_explicit_consent:
                raise RequestOverwriteForbiddenError(
                    f"RequestCard '{card.request_id}' already exists and cannot be overwritten "
                    "without client_explicit_consent=True."
                )
            updated_card = RequestCard(
                request_id=card.request_id,
                company_id=card.company_id,
                verbatim_text=card.verbatim_text,
                created_at=_utc_now_iso(),
                version=int(existing["version"]) + 1,
                previous_verbatim_text=existing["verbatim_text"],
            )
            self._conn.execute(
                """
                UPDATE request_cards
                SET verbatim_text = ?, content_hash = ?, version = ?,
                    previous_verbatim_text = ?, created_at = ?
                WHERE request_id = ?
                """,
                (
                    updated_card.verbatim_text,
                    updated_card.content_hash,
                    updated_card.version,
                    updated_card.previous_verbatim_text,
                    updated_card.created_at,
                    updated_card.request_id,
                ),
            )
            self._conn.commit()
            return updated_card

        self._conn.execute(
            """
            INSERT INTO request_cards (
                request_id, company_id, verbatim_text, content_hash,
                version, previous_verbatim_text, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                card.request_id,
                card.company_id,
                card.verbatim_text,
                card.content_hash,
                card.version,
                card.previous_verbatim_text,
                card.created_at,
            ),
        )
        self._conn.commit()
        return card

    def get_request_card(self, request_id: str) -> RequestCard:
        row = self._conn.execute(
            "SELECT * FROM request_cards WHERE request_id = ?", (request_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"RequestCard '{request_id}' not found.")
        return RequestCard(
            request_id=row["request_id"],
            company_id=row["company_id"],
            verbatim_text=row["verbatim_text"],
            created_at=row["created_at"],
            version=row["version"],
            previous_verbatim_text=row["previous_verbatim_text"],
        )

    def upsert_fact(self, fact: CompanyFact) -> CompanyFact:
        """Insert or update a CompanyFact in active profile (CORE-06)."""
        if fact.verified_by_user is not True:
            raise UnverifiedProfileChangeError(
                f"Запрещено добавление или изменение факта '{fact.fact_id}' без "
                "подтверждения пользователя (verified_by_user=True) [CORE-06]."
            )
        self.ensure_company(fact.company_id)
        self._conn.execute(
            """
            INSERT INTO company_facts (
                fact_id, company_id, category, label, value_json,
                unit, period, source_type, source_ref, snapshot_date, verified_by_user
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(fact_id) DO UPDATE SET
                company_id = excluded.company_id,
                category = excluded.category,
                label = excluded.label,
                value_json = excluded.value_json,
                unit = excluded.unit,
                period = excluded.period,
                source_type = excluded.source_type,
                source_ref = excluded.source_ref,
                snapshot_date = excluded.snapshot_date,
                verified_by_user = excluded.verified_by_user
            """,
            (
                fact.fact_id,
                fact.company_id,
                fact.category,
                fact.label,
                json.dumps(fact.value, ensure_ascii=False),
                fact.unit,
                fact.period,
                fact.source_type,
                fact.source_ref,
                fact.snapshot_date,
                1 if fact.verified_by_user else 0,
            ),
        )
        self._conn.commit()
        return fact

    def get_fact(self, fact_id: str) -> CompanyFact:
        row = self._conn.execute(
            "SELECT * FROM company_facts WHERE fact_id = ?", (fact_id,)
        ).fetchone()
        if row is None:
            raise FactNotFoundError(f"CompanyFact '{fact_id}' not found.")
        return CompanyFact(
            fact_id=row["fact_id"],
            company_id=row["company_id"],
            category=row["category"],
            label=row["label"],
            value=json.loads(row["value_json"]),
            unit=row["unit"],
            period=row["period"],
            source_type=row["source_type"],
            source_ref=row["source_ref"],
            snapshot_date=row["snapshot_date"],
            verified_by_user=bool(row["verified_by_user"]),
        )

    def list_facts(self, company_id: Optional[str] = None) -> List[CompanyFact]:
        if company_id is None:
            rows = self._conn.execute("SELECT fact_id FROM company_facts ORDER BY fact_id").fetchall()
        else:
            rows = self._conn.execute(
                "SELECT fact_id FROM company_facts WHERE company_id = ? ORDER BY fact_id",
                (company_id,),
            ).fetchall()
        return [self.get_fact(r["fact_id"]) for r in rows]

    def explain_fact(self, fact_id: str) -> Dict[str, Any]:
        """Answer 'Where does this number come from?' ('откуда эта цифра') (DATA-02, FIN-03)."""
        fact = self.get_fact(fact_id)
        summary = (
            f"Показатель «{fact.label}» = {fact.value} {fact.unit} (период: {fact.period}). "
            f"Источник: {fact.source_type} ({fact.source_ref}), "
            f"дата среза: {fact.snapshot_date}, подтверждено клиентом: "
            f"{'да' if fact.verified_by_user else 'нет'}."
        )
        return {
            "fact_id": fact.fact_id,
            "category": fact.category,
            "label": fact.label,
            "value": fact.value,
            "unit": fact.unit,
            "period": fact.period,
            "source_type": fact.source_type,
            "source_ref": fact.source_ref,
            "snapshot_date": fact.snapshot_date,
            "verified_by_user": fact.verified_by_user,
            "explanation": summary,
        }

    def save_artifact(self, artifact: ArtifactRecord) -> ArtifactRecord:
        self.ensure_company(artifact.company_id)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO artifacts (
                artifact_id, company_id, department_id, task_id,
                title, content, artifact_type, is_demo, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                artifact.artifact_id,
                artifact.company_id,
                artifact.department_id,
                artifact.task_id,
                artifact.title,
                artifact.content,
                artifact.artifact_type,
                1 if artifact.is_demo else 0,
                artifact.created_at,
            ),
        )
        self._conn.commit()
        return artifact

    def get_artifact(self, artifact_id: str) -> ArtifactRecord:
        row = self._conn.execute(
            "SELECT * FROM artifacts WHERE artifact_id = ?", (artifact_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"Artifact '{artifact_id}' not found.")
        return ArtifactRecord(
            artifact_id=row["artifact_id"],
            company_id=row["company_id"],
            department_id=row["department_id"],
            task_id=row["task_id"],
            title=row["title"],
            content=row["content"],
            artifact_type=row["artifact_type"],
            is_demo=bool(row["is_demo"]),
            created_at=row["created_at"],
        )

    def list_artifacts(
        self,
        company_id: Optional[str] = None,
        *,
        include_demo: bool = True,
        department_id: Optional[str] = None,
    ) -> List[ArtifactRecord]:
        clauses: List[str] = []
        params: List[Any] = []
        if company_id is not None:
            clauses.append("company_id = ?")
            params.append(company_id)
        if not include_demo:
            clauses.append("is_demo = 0")
        if department_id is not None:
            clauses.append("department_id = ?")
            params.append(department_id)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(
            f"SELECT artifact_id FROM artifacts {where_sql} ORDER BY created_at ASC, artifact_id ASC",
            tuple(params),
        ).fetchall()
        return [self.get_artifact(r["artifact_id"]) for r in rows]

    def save_decision(self, decision: DecisionRecord) -> DecisionRecord:
        self.ensure_company(decision.company_id)
        self._conn.execute(
            """
            INSERT OR REPLACE INTO decisions (
                decision_id, company_id, title, decision_text,
                author, decided_at, related_task_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                decision.decision_id,
                decision.company_id,
                decision.title,
                decision.decision_text,
                decision.author,
                decision.decided_at,
                decision.related_task_id,
            ),
        )
        self._conn.commit()
        return decision

    def get_decision(self, decision_id: str) -> DecisionRecord:
        row = self._conn.execute(
            "SELECT * FROM decisions WHERE decision_id = ?", (decision_id,)
        ).fetchone()
        if row is None:
            raise KeyError(f"Decision '{decision_id}' not found.")
        return DecisionRecord(
            decision_id=row["decision_id"],
            company_id=row["company_id"],
            title=row["title"],
            decision_text=row["decision_text"],
            author=row["author"],
            decided_at=row["decided_at"],
            related_task_id=row["related_task_id"],
        )

    def list_decisions(self, company_id: Optional[str] = None) -> List[DecisionRecord]:
        if company_id is None:
            rows = self._conn.execute(
                "SELECT decision_id FROM decisions ORDER BY decided_at ASC, decision_id ASC"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT decision_id FROM decisions WHERE company_id = ? ORDER BY decided_at ASC, decision_id ASC",
                (company_id,),
            ).fetchall()
        return [self.get_decision(r["decision_id"]) for r in rows]


class DepartmentGateway:
    """Gateway controlling all interactions between CEO and Departments (CORE-01..04, CORE-07)."""

    def __init__(
        self,
        db: BaiasDatabase,
        max_agents_without_approval: int = 5,
    ) -> None:
        if max_agents_without_approval < 1:
            raise ValueError("max_agents_without_approval must be >= 1.")
        self.db = db
        self.max_agents_without_approval = max_agents_without_approval
        self._approved_tasks_over_threshold: Dict[str, bool] = {}
        self._joint_tasks: Dict[str, JointTaskRecord] = {}
        self._submission_counter = 0
        self._declaration_counter = 0

    def grant_human_approval_for_agents(self, task_id: str, approved: bool = True) -> None:
        """Explicitly record human approval to exceed max_agents_without_approval for task_id."""
        self._approved_tasks_over_threshold[task_id] = approved

    def declare_agent(
        self,
        task_id: str,
        department_id: str,
        agent_role: str,
        purpose: str,
        estimated_cost_usd: float,
        *,
        human_approved: bool = False,
    ) -> AgentDeclaration:
        """Declare an agent before creation and enforce agent count threshold (CORE-02, CORE-03)."""
        for field_name, val in (
            ("task_id", task_id),
            ("department_id", department_id),
            ("agent_role", agent_role),
            ("purpose", purpose),
        ):
            if not isinstance(val, str) or not val.strip():
                raise ValueError(f"declare_agent: '{field_name}' must be a non-empty string.")
        if estimated_cost_usd < 0:
            raise ValueError("declare_agent: 'estimated_cost_usd' cannot be negative.")

        current_count = self.get_task_agent_count(task_id)
        is_approved = human_approved or self._approved_tasks_over_threshold.get(task_id, False)
        if current_count + 1 > self.max_agents_without_approval and not is_approved:
            raise HumanApprovalRequiredError(
                f"Превышен порог агентов для задачи '{task_id}': "
                f"{current_count + 1} > {self.max_agents_without_approval}. "
                "Требуется подтверждение человека [CORE-02]."
            )

        self._declaration_counter += 1
        declaration_id = f"agdecl-{task_id}-{self._declaration_counter}"
        decl = AgentDeclaration(
            declaration_id=declaration_id,
            task_id=task_id,
            department_id=department_id,
            agent_role=agent_role,
            purpose=purpose,
            estimated_cost_usd=float(estimated_cost_usd),
            spawned=False,
        )
        self.db.connection.execute(
            """
            INSERT INTO agent_declarations (
                declaration_id, task_id, department_id, agent_role,
                purpose, estimated_cost_usd, declared_at, spawned
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                decl.declaration_id,
                decl.task_id,
                decl.department_id,
                decl.agent_role,
                decl.purpose,
                decl.estimated_cost_usd,
                decl.declared_at,
            ),
        )
        self.db.connection.commit()
        return decl

    def spawn_agent(self, declaration_id: Optional[str]) -> AgentDeclaration:
        """Mark a previously declared agent as spawned; reject undeclared agents (CORE-03)."""
        if not declaration_id or not isinstance(declaration_id, str):
            raise UndeclaredAgentError(
                "Создание агента без предварительной регистрации в реестре (declare_agent) запрещено [CORE-03]."
            )
        row = self.db.connection.execute(
            "SELECT * FROM agent_declarations WHERE declaration_id = ?",
            (declaration_id,),
        ).fetchone()
        if row is None:
            raise UndeclaredAgentError(
                f"Объявление агента '{declaration_id}' не найдено в реестре [CORE-03]."
            )
        self.db.connection.execute(
            "UPDATE agent_declarations SET spawned = 1 WHERE declaration_id = ?",
            (declaration_id,),
        )
        self.db.connection.commit()
        return AgentDeclaration(
            declaration_id=row["declaration_id"],
            task_id=row["task_id"],
            department_id=row["department_id"],
            agent_role=row["agent_role"],
            purpose=row["purpose"],
            estimated_cost_usd=float(row["estimated_cost_usd"]),
            declared_at=row["declared_at"],
            spawned=True,
        )

    def get_task_agent_count(self, task_id: str) -> int:
        row = self.db.connection.execute(
            "SELECT COUNT(*) AS cnt FROM agent_declarations WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        return int(row["cnt"]) if row else 0

    def list_declared_agents(self, task_id: Optional[str] = None) -> List[AgentDeclaration]:
        if task_id is None:
            rows = self.db.connection.execute(
                "SELECT * FROM agent_declarations ORDER BY declared_at ASC"
            ).fetchall()
        else:
            rows = self.db.connection.execute(
                "SELECT * FROM agent_declarations WHERE task_id = ? ORDER BY declared_at ASC",
                (task_id,),
            ).fetchall()
        return [
            AgentDeclaration(
                declaration_id=r["declaration_id"],
                task_id=r["task_id"],
                department_id=r["department_id"],
                agent_role=r["agent_role"],
                purpose=r["purpose"],
                estimated_cost_usd=float(r["estimated_cost_usd"]),
                declared_at=r["declared_at"],
                spawned=bool(r["spawned"]),
            )
            for r in rows
        ]

    def submit_deliverable(
        self,
        *,
        task_id: str,
        company_id: str,
        department_id: str,
        artifact: ArtifactRecord,
        acceptance_act: Optional[DepartmentAcceptanceAct],
    ) -> DepartmentSubmission:
        """Accept department work result only if accompanied by a complete DepartmentAcceptanceAct (CORE-07)."""
        if acceptance_act is None or not isinstance(acceptance_act, DepartmentAcceptanceAct):
            raise AcceptanceActValidationError(
                "Сдача результата отклонена: отсутствует обязательный акт приёмки "
                "(DepartmentAcceptanceAct) [CORE-07]."
            )
        acceptance_act.validate()

        if artifact.task_id != task_id or artifact.department_id != department_id:
            raise AcceptanceActValidationError(
                "Несоответствие task_id или department_id между артефактом и сдачей."
            )

        self.db.save_artifact(artifact)
        self._submission_counter += 1
        submission_id = f"sub-{task_id}-{department_id}-{self._submission_counter}"
        submission = DepartmentSubmission(
            submission_id=submission_id,
            task_id=task_id,
            company_id=company_id,
            department_id=department_id,
            artifact=artifact,
            acceptance_act=acceptance_act,
        )
        self.db.connection.execute(
            """
            INSERT INTO department_submissions (
                submission_id, task_id, company_id, department_id,
                artifact_id, acceptance_act_json, submitted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                submission.submission_id,
                submission.task_id,
                submission.company_id,
                submission.department_id,
                artifact.artifact_id,
                json.dumps(acceptance_act.to_dict(), ensure_ascii=False),
                submission.submitted_at,
            ),
        )
        self.db.connection.commit()

        if task_id in self._joint_tasks:
            joint = self._joint_tasks[task_id]
            if department_id in joint.participant_departments:
                joint.participant_reports[department_id] = submission

        return submission

    def create_joint_task(
        self,
        *,
        task_id: str,
        company_id: str,
        verbatim_task: str,
        lead_department: str,
        participant_departments: Sequence[str],
    ) -> JointTaskRecord:
        """Register a multi-department task with one lead_department and participant_departments (CORE-04)."""
        if not isinstance(lead_department, str) or not lead_department.strip():
            raise ValueError("lead_department must be a non-empty string.")
        participants = tuple(dict.fromkeys(participant_departments))
        if not participants:
            raise ValueError("participant_departments must contain at least one department.")
        if any(not isinstance(d, str) or not d.strip() for d in participants):
            raise ValueError("All participant_departments must be non-empty strings.")

        record = JointTaskRecord(
            task_id=task_id,
            company_id=company_id,
            verbatim_task=verbatim_task,
            lead_department=lead_department,
            participant_departments=participants,
        )
        self._joint_tasks[task_id] = record
        return record

    def submit_participant_report(
        self,
        task_id: str,
        submission: DepartmentSubmission,
    ) -> JointTaskRecord:
        """Record a participant department's validated submission for a joint task (CORE-04)."""
        if task_id not in self._joint_tasks:
            raise KeyError(f"Joint task '{task_id}' is not registered.")
        joint = self._joint_tasks[task_id]
        if submission.department_id not in joint.participant_departments:
            raise ValueError(
                f"Department '{submission.department_id}' is not a participant of joint task '{task_id}'."
            )
        joint.participant_reports[submission.department_id] = submission
        return joint

    def finalize_joint_task(
        self,
        *,
        task_id: str,
        lead_artifact: ArtifactRecord,
        lead_acceptance_act: DepartmentAcceptanceAct,
    ) -> DepartmentSubmission:
        """Finalize a joint task by the lead department after all participants have reported (CORE-04)."""
        if task_id not in self._joint_tasks:
            raise KeyError(f"Joint task '{task_id}' is not registered.")
        joint = self._joint_tasks[task_id]
        if lead_artifact.department_id != joint.lead_department:
            raise ValueError(
                f"Only lead_department '{joint.lead_department}' can finalize joint task '{task_id}'."
            )
        missing_participants = [
            dep for dep in joint.participant_departments if dep not in joint.participant_reports
        ]
        if missing_participants:
            raise AcceptanceActValidationError(
                f"Невозможно завершить совместную задачу '{task_id}': "
                f"не получены отчёты от отделов-участников {missing_participants} [CORE-04]."
            )

        final_submission = self.submit_deliverable(
            task_id=task_id,
            company_id=joint.company_id,
            department_id=joint.lead_department,
            artifact=lead_artifact,
            acceptance_act=lead_acceptance_act,
        )
        joint.consolidated_submission = final_submission
        return final_submission

    def get_joint_task(self, task_id: str) -> JointTaskRecord:
        if task_id not in self._joint_tasks:
            raise KeyError(f"Joint task '{task_id}' not found.")
        return self._joint_tasks[task_id]


class DemoDepartmentStub:
    """Stub department demonstrating end-to-end compliance with CORE-01, CORE-03, CORE-07, DEL-03."""

    def __init__(
        self,
        department_id: str = "development",
        is_demo: bool = True,
    ) -> None:
        self.department_id = department_id
        self.is_demo = is_demo

    def execute_task(
        self,
        gateway: DepartmentGateway,
        request_card: RequestCard,
        *,
        task_id: str,
        next_recipient: str = "CEO",
        used_fact_ids: Optional[Sequence[str]] = None,
    ) -> DepartmentSubmission:
        """Declare an agent, produce an artifact, form a complete Acceptance Act, and submit via gateway."""
        decl = gateway.declare_agent(
            task_id=task_id,
            department_id=self.department_id,
            agent_role=f"{self.department_id}_lead_analyst",
            purpose=f"Выполнение задачи по запросу {request_card.request_id}",
            estimated_cost_usd=0.05,
        )
        gateway.spawn_agent(decl.declaration_id)

        sources: List[str] = [f"RequestCard:{request_card.request_id}"]
        if used_fact_ids:
            for fid in used_fact_ids:
                sources.append(f"CompanyFact:{fid}")

        artifact = ArtifactRecord(
            artifact_id=f"art-{task_id}-{self.department_id}",
            company_id=request_card.company_id,
            department_id=self.department_id,
            task_id=task_id,
            title=f"Отчёт отдела {self.department_id} по задаче {task_id}",
            content=(
                f"Исходный запрос клиента: {request_card.verbatim_text}\n"
                f"Результат работы отдела {self.department_id}: сформирован план действий."
            ),
            artifact_type="department_report",
            is_demo=self.is_demo,
        )

        act = DepartmentAcceptanceAct(
            verbatim_task=request_card.verbatim_text,
            interpreted_task=(
                f"Проанализировать запрос клиента и подготовить структурированный отчёт "
                f"отдела '{self.department_id}'."
            ),
            steps_taken=[
                "Зарегистрирован аналитический агент в реестре объявлений (CORE-03)",
                "Прочитана неизменяемая карточка запроса RequestCard (APP-02)",
                "Сформирован результирующий артефакт с маркировкой контура (DEL-03)",
            ],
            data_sources_used=sources,
            checks_passed=[
                "Проверка целостности исходного текста задачи (SHA-256)",
                "Полнота 7 обязательных блоков акта приёмки (CORE-07)",
            ],
            limitations_and_unchecked=[
                "Демо-режим отдела-заглушки: внешние платные API не вызывались",
            ],
            verdict="ГОТОВО К ПРИЁМКЕ",
            next_recipient=next_recipient,
        )

        return gateway.submit_deliverable(
            task_id=task_id,
            company_id=request_card.company_id,
            department_id=self.department_id,
            artifact=artifact,
            acceptance_act=act,
        )


DEPARTMENT_PRICES_RUB: Dict[str, int] = {
    "development": 3900,
    "it": 4900,
    "finance": 3900,
    "accounting": 4900,
}

DEPARTMENT_NAMES_RU: Dict[str, str] = {
    "development": "Развитие",
    "it": "IT",
    "finance": "Финансы",
    "accounting": "Бухгалтерия",
}

MIN_SERVER_RENTAL_RUB: int = 2500


@dataclass(frozen=True)
class SubscriptionQuote:
    """Detailed calculation result for the BAIAS subscription constructor (MON-01, MON-02)."""

    selected_departments: Tuple[str, ...]
    departments_Count: int
    departments_base_rub: int
    discount_percent: int
    discount_amount_rub: int
    departments_discounted_rub: int
    server_rental_rub: int
    total_monthly_rub: int


class SubscriptionCalculator:
    """Subscription constructor calculator implementing MON-01 and MON-02 pricing & discounts."""

    PRICES_RUB: Dict[str, int] = dict(DEPARTMENT_PRICES_RUB)
    MIN_SERVER_RUB: int = MIN_SERVER_RENTAL_RUB

    @classmethod
    def get_discount_percent(cls, department_count: int) -> int:
        if department_count <= 1:
            return 0
        if department_count == 2:
            return 10
        if department_count == 3:
            return 15
        return 25

    @classmethod
    def calculate(
        cls,
        departments: Iterable[str],
        *,
        include_server: bool = True,
        server_rental_rub: int = MIN_SERVER_RENTAL_RUB,
    ) -> SubscriptionQuote:
        unique_depts: List[str] = []
        for d in departments:
            norm = d.strip().lower() if isinstance(d, str) else ""
            ru_to_id = {
                "развитие": "development",
                "ит": "it",
                "it": "it",
                "финансы": "finance",
                "бухгалтерия": "accounting",
            }
            norm = ru_to_id.get(norm, norm)
            if norm not in cls.PRICES_RUB:
                raise SubscriptionConfigError(
                    f"Неизвестный отдел '{d}'. Доступные отделы: {list(cls.PRICES_RUB.keys())}."
                )
            if norm not in unique_depts:
                unique_depts.append(norm)

        if not unique_depts:
            raise SubscriptionConfigError("Необходимо выбрать хотя бы один отдел.")

        if include_server:
            if server_rental_rub < cls.MIN_SERVER_RUB:
                raise SubscriptionConfigError(
                    f"Стоимость аренды сервера не может быть меньше {cls.MIN_SERVER_RUB} ₽."
                )
            actual_server_rub = int(server_rental_rub)
        else:
            actual_server_rub = 0

        base_sum = sum(cls.PRICES_RUB[d] for d in unique_depts)
        dept_count = len(unique_depts)
        discount_pct = cls.get_discount_percent(dept_count)
        discount_amount = (base_sum * discount_pct) // 100
        discounted_depts = base_sum - discount_amount
        total_rub = discounted_depts + actual_server_rub

        return SubscriptionQuote(
            selected_departments=tuple(unique_depts),
            departments_Count=dept_count,
            departments_base_rub=base_sum,
            discount_percent=discount_pct,
            discount_amount_rub=discount_amount,
            departments_discounted_rub=discounted_depts,
            server_rental_rub=actual_server_rub,
            total_monthly_rub=total_rub,
        )


class BAIASPlatform:
    """Unified facade combining Mode switching, RequestCard, 3-Layer Memory,
    GuidingQuestionsRegistry, DepartmentGateway, and SubscriptionCalculator.
    """

    def __init__(
        self,
        db_path: str = ":memory:",
        max_agents_without_approval: int = 5,
    ) -> None:
        self.db = BaiasDatabase(db_path=db_path)
        self.questions_registry = GuidingQuestionsRegistry()
        self.gateway = DepartmentGateway(
            db=self.db,
            max_agents_without_approval=max_agents_without_approval,
        )
        self.subscription_calculator = SubscriptionCalculator()

    def register_company(
        self,
        company_id: str,
        name: str,
        initial_mode: Mode = Mode.A_STARTUP,
        departments: Optional[Sequence[str]] = None,
    ) -> None:
        self.db.ensure_company(
            company_id=company_id,
            name=name,
            initial_mode=initial_mode,
            departments=departments,
        )

    def switch_company_mode(self, company_id: str, new_mode: Mode) -> Mode:
        """Switch mode while preserving all company departments, profile facts, and artifacts (APP-03)."""
        return self.db.switch_mode(company_id, new_mode)

    def create_request_card(
        self,
        request_id: str,
        company_id: str,
        verbatim_text: str,
    ) -> RequestCard:
        card = RequestCard(
            request_id=request_id,
            company_id=company_id,
            verbatim_text=verbatim_text,
        )
        return self.db.save_request_card(card, client_explicit_consent=False)

    def update_request_card(
        self,
        request_id: str,
        new_verbatim_text: str,
        *,
        client_explicit_consent: bool = False,
    ) -> RequestCard:
        existing = self.db.get_request_card(request_id)
        updated = existing.update_verbatim(
            new_verbatim_text,
            client_explicit_consent=client_explicit_consent,
        )
        return self.db.save_request_card(
            updated,
            client_explicit_consent=client_explicit_consent,
        )

    def add_or_update_fact(self, fact: CompanyFact) -> CompanyFact:
        return self.db.upsert_fact(fact)

    def explain_fact(self, fact_id: str) -> Dict[str, Any]:
        return self.db.explain_fact(fact_id)

    def record_decision(self, decision: DecisionRecord) -> DecisionRecord:
        return self.db.save_decision(decision)

    def close(self) -> None:
        self.db.close()
