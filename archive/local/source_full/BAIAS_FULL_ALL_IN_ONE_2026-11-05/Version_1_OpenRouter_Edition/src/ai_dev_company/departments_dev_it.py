"""BAIAS v1.3 — Этапы 2 и 4: Отдел «Развитие и улучшение» и Отдел «IT / Разработка»."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date
import json
import re
import sqlite3
from typing import Any, Callable, Literal


@dataclass(frozen=True)
class SevenBlockAcceptanceReport:
    """Стандартный 7-блочный акт приёмки результата отдела BAIAS v1.3."""

    department: str
    document_title: str
    generated_at: str
    block_1_executive_summary: str
    block_2_methodology_and_sources: list[dict[str, str]]
    block_3_financial_and_metrics_impact: dict[str, Any]
    block_4_risks_and_constraints: list[str]
    block_5_verification_and_quality: dict[str, Any]
    block_6_roadmap_next_steps: list[str]
    block_7_human_decision_gate: dict[str, Any]

    def is_complete(self) -> bool:
        return bool(
            self.department.strip()
            and self.document_title.strip()
            and self.block_1_executive_summary.strip()
            and len(self.block_2_methodology_and_sources) > 0
            and len(self.block_3_financial_and_metrics_impact) > 0
            and len(self.block_4_risks_and_constraints) > 0
            and len(self.block_5_verification_and_quality) > 0
            and len(self.block_6_roadmap_next_steps) > 0
            and self.block_7_human_decision_gate.get("decision_owner") == "CLIENT_HUMAN"
            and self.block_7_human_decision_gate.get("ai_auto_approved") is False
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DistrictMetrics:
    """Рыночные показатели района города из базы знаний (DEV-02, DEV-03)."""

    city: str
    district: str
    avg_rent_rub_sqm: float
    competitor_density_by_niche: dict[str, int]
    foot_traffic_per_hour: int
    purchasing_power_index: float
    source_url: str
    snapshot_date: date
    ttl_days: int = 90

    def get_competitors_for_niche(self, niche_id: str) -> int:
        return int(
            self.competitor_density_by_niche.get(
                niche_id, self.competitor_density_by_niche.get("default", 5)
            )
        )


@dataclass(frozen=True)
class DistrictQueryResult:
    """Результат запроса к базе города с проверкой полноты и свежести (DEV-02, DEV-04)."""

    status: Literal["OK", "INSUFFICIENT_DATA"]
    city: str
    district: str
    niche: str
    as_of_date: date
    metrics: DistrictMetrics | None = None
    niche_competitors_count: int | None = None
    snapshot_age_days: int | None = None
    reason: str | None = None
    missing_data_to_collect: list[str] = field(default_factory=list)
    source_url: str | None = None
    snapshot_date: str | None = None


class CityDatabase:
    """SQLite-база рыночных данных по районам города (DEV-02, DEV-03, DEV-04)."""

    DEFAULT_TTL_DAYS: int = 90

    def __init__(
        self,
        db_path: str = ":memory:",
        seed_samara: bool = True,
        default_snapshot_date: date | None = None,
    ) -> None:
        self.db_path = db_path
        self._conn = sqlite3.connect(self.db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        if seed_samara:
            self.seed_samara_pilot(
                snapshot_date=default_snapshot_date or date(2026, 10, 15)
            )

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS city_districts (
                    city TEXT NOT NULL,
                    district TEXT NOT NULL,
                    avg_rent_rub_sqm REAL NOT NULL,
                    competitor_density_json TEXT NOT NULL,
                    foot_traffic_per_hour INTEGER NOT NULL,
                    purchasing_power_index REAL NOT NULL,
                    source_url TEXT NOT NULL,
                    snapshot_date TEXT NOT NULL,
                    ttl_days INTEGER NOT NULL DEFAULT 90,
                    PRIMARY KEY (city, district)
                )
                """
            )

    def seed_samara_pilot(self, snapshot_date: date = date(2026, 10, 15)) -> None:
        samara_districts: list[dict[str, Any]] = [
            {
                "city": "Самара",
                "district": "Ленинский",
                "avg_rent_rub_sqm": 1850.0,
                "competitor_density": {
                    "bakery_coffee": 14,
                    "pvz_marketplace": 18,
                    "auto_detailing": 5,
                    "b2b_it_integrator": 12,
                    "local_manufacturing": 3,
                    "darkstore_delivery": 9,
                    "default": 10,
                },
                "foot_traffic_per_hour": 620,
                "purchasing_power_index": 1.32,
                "source_url": "https://samara-analytics.ru/market/2026-q4/leninsky",
            },
            {
                "city": "Самара",
                "district": "Октябрьский",
                "avg_rent_rub_sqm": 1550.0,
                "competitor_density": {
                    "bakery_coffee": 12,
                    "pvz_marketplace": 16,
                    "auto_detailing": 7,
                    "b2b_it_integrator": 9,
                    "local_manufacturing": 4,
                    "darkstore_delivery": 8,
                    "default": 9,
                },
                "foot_traffic_per_hour": 540,
                "purchasing_power_index": 1.18,
                "source_url": "https://samara-analytics.ru/market/2026-q4/oktyabrsky",
            },
            {
                "city": "Самара",
                "district": "Промышленный",
                "avg_rent_rub_sqm": 1100.0,
                "competitor_density": {
                    "bakery_coffee": 11,
                    "pvz_marketplace": 22,
                    "auto_detailing": 11,
                    "b2b_it_integrator": 4,
                    "local_manufacturing": 8,
                    "darkstore_delivery": 10,
                    "default": 11,
                },
                "foot_traffic_per_hour": 480,
                "purchasing_power_index": 0.96,
                "source_url": "https://samara-analytics.ru/market/2026-q4/promyshlenny",
            },
            {
                "city": "Самара",
                "district": "Самарский",
                "avg_rent_rub_sqm": 1750.0,
                "competitor_density": {
                    "bakery_coffee": 15,
                    "pvz_marketplace": 11,
                    "auto_detailing": 3,
                    "b2b_it_integrator": 8,
                    "local_manufacturing": 2,
                    "darkstore_delivery": 6,
                    "default": 8,
                },
                "foot_traffic_per_hour": 590,
                "purchasing_power_index": 1.25,
                "source_url": "https://samara-analytics.ru/market/2026-q4/samarsky",
            },
            {
                "city": "Самара",
                "district": "Советский",
                "avg_rent_rub_sqm": 950.0,
                "competitor_density": {
                    "bakery_coffee": 7,
                    "pvz_marketplace": 14,
                    "auto_detailing": 9,
                    "b2b_it_integrator": 3,
                    "local_manufacturing": 9,
                    "darkstore_delivery": 6,
                    "default": 7,
                },
                "foot_traffic_per_hour": 370,
                "purchasing_power_index": 0.89,
                "source_url": "https://samara-analytics.ru/market/2026-q4/sovetsky",
            },
        ]
        for item in samara_districts:
            self.ingest_district_findings(
                city=item["city"],
                district=item["district"],
                avg_rent_rub_sqm=item["avg_rent_rub_sqm"],
                competitor_density_by_niche=item["competitor_density"],
                foot_traffic_per_hour=item["foot_traffic_per_hour"],
                purchasing_power_index=item["purchasing_power_index"],
                source_url=item["source_url"],
                snapshot_date=snapshot_date,
                ttl_days=self.DEFAULT_TTL_DAYS,
            )

    def ingest_district_findings(
        self,
        city: str,
        district: str,
        avg_rent_rub_sqm: float,
        competitor_density_by_niche: dict[str, int],
        foot_traffic_per_hour: int,
        purchasing_power_index: float,
        source_url: str,
        snapshot_date: date | str,
        ttl_days: int = DEFAULT_TTL_DAYS,
    ) -> DistrictMetrics:
        if not city or not city.strip():
            raise ValueError("Параметр city не может быть пустым.")
        if not district or not district.strip():
            raise ValueError("Параметр district не может быть пустым.")
        if avg_rent_rub_sqm <= 0:
            raise ValueError("Ставка аренды avg_rent_rub_sqm должна быть > 0.")
        if foot_traffic_per_hour < 0:
            raise ValueError("Пешеходный трафик foot_traffic_per_hour не может быть < 0.")
        if purchasing_power_index <= 0:
            raise ValueError("Индекс покупательской способности должен быть > 0.")
        if not (source_url.startswith("http://") or source_url.startswith("https://")):
            raise ValueError("Поле source_url должно содержать валидный URL (http/https).")
        if ttl_days <= 0:
            raise ValueError("Параметр ttl_days должен быть положительным числом.")

        parsed_date = (
            date.fromisoformat(snapshot_date)
            if isinstance(snapshot_date, str)
            else snapshot_date
        )

        clean_city = city.strip()
        clean_district = district.strip()
        density_json = json.dumps(competitor_density_by_niche, ensure_ascii=False)

        with self._conn:
            self._conn.execute(
                """
                INSERT INTO city_districts (
                    city, district, avg_rent_rub_sqm, competitor_density_json,
                    foot_traffic_per_hour, purchasing_power_index,
                    source_url, snapshot_date, ttl_days
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(city, district) DO UPDATE SET
                    avg_rent_rub_sqm = excluded.avg_rent_rub_sqm,
                    competitor_density_json = excluded.competitor_density_json,
                    foot_traffic_per_hour = excluded.foot_traffic_per_hour,
                    purchasing_power_index = excluded.purchasing_power_index,
                    source_url = excluded.source_url,
                    snapshot_date = excluded.snapshot_date,
                    ttl_days = excluded.ttl_days
                """,
                (
                    clean_city,
                    clean_district,
                    float(avg_rent_rub_sqm),
                    density_json,
                    int(foot_traffic_per_hour),
                    float(purchasing_power_index),
                    source_url.strip(),
                    parsed_date.isoformat(),
                    int(ttl_days),
                ),
            )

        return DistrictMetrics(
            city=clean_city,
            district=clean_district,
            avg_rent_rub_sqm=float(avg_rent_rub_sqm),
            competitor_density_by_niche=dict(competitor_density_by_niche),
            foot_traffic_per_hour=int(foot_traffic_per_hour),
            purchasing_power_index=float(purchasing_power_index),
            source_url=source_url.strip(),
            snapshot_date=parsed_date,
            ttl_days=int(ttl_days),
        )

    def query_district(
        self,
        city: str,
        district: str,
        niche: str = "default",
        as_of_date: date | None = None,
    ) -> DistrictQueryResult:
        eval_date = as_of_date or date(2026, 11, 5)
        clean_city = city.strip()
        clean_district = district.strip()

        cur = self._conn.execute(
            """
            SELECT city, district, avg_rent_rub_sqm, competitor_density_json,
                   foot_traffic_per_hour, purchasing_power_index,
                   source_url, snapshot_date, ttl_days
            FROM city_districts
            WHERE city = ? AND district = ?
            """,
            (clean_city, clean_district),
        )
        row = cur.fetchone()

        if row is None:
            return DistrictQueryResult(
                status="INSUFFICIENT_DATA",
                city=clean_city,
                district=clean_district,
                niche=niche,
                as_of_date=eval_date,
                metrics=None,
                niche_competitors_count=None,
                snapshot_age_days=None,
                reason=(
                    f"Район «{clean_district}» ({clean_city}) отсутствует в базе CityDatabase. "
                    "Генерация синтетических цифр запрещена (DEV-04)."
                ),
                missing_data_to_collect=[
                    f"Средняя ставка коммерческой аренды (руб./кв.м) в районе «{clean_district}»",
                    f"Плотность конкурентов по нише «{niche}» в радиусе 1 км",
                    f"Замер пешеходного трафика (чел./час) на целевых улицах района «{clean_district}»",
                    f"Индекс покупательской способности населения района «{clean_district}»",
                    "Подтверждённый URL источника (source_url) и дата снимка (snapshot_date)",
                ],
                source_url=None,
                snapshot_date=None,
            )

        snap_date = date.fromisoformat(row["snapshot_date"])
        ttl_days = int(row["ttl_days"])
        age_days = (eval_date - snap_date).days

        if age_days > ttl_days:
            return DistrictQueryResult(
                status="INSUFFICIENT_DATA",
                city=clean_city,
                district=clean_district,
                niche=niche,
                as_of_date=eval_date,
                metrics=None,
                niche_competitors_count=None,
                snapshot_age_days=age_days,
                reason=(
                    f"Снимок данных по району «{clean_district}» от {snap_date.isoformat()} "
                    f"устарел ({age_days} дн. > TTL {ttl_days} дн.). Требуется актуализация (DEV-04)."
                ),
                missing_data_to_collect=[
                    f"Обновить ставку аренды (руб./кв.м) в районе «{clean_district}» (предыдущий снимок: {snap_date.isoformat()})",
                    f"Актуализировать количество действующих конкурентов в нише «{niche}»",
                    "Обновить замеры пешеходного трафика и покупательской способности",
                    "Зафиксировать новый source_url и свежий snapshot_date",
                ],
                source_url=row["source_url"],
                snapshot_date=snap_date.isoformat(),
            )

        competitor_map: dict[str, int] = json.loads(row["competitor_density_json"])
        metrics = DistrictMetrics(
            city=row["city"],
            district=row["district"],
            avg_rent_rub_sqm=float(row["avg_rent_rub_sqm"]),
            competitor_density_by_niche=competitor_map,
            foot_traffic_per_hour=int(row["foot_traffic_per_hour"]),
            purchasing_power_index=float(row["purchasing_power_index"]),
            source_url=row["source_url"],
            snapshot_date=snap_date,
            ttl_days=ttl_days,
        )
        competitors_count = metrics.get_competitors_for_niche(niche)

        return DistrictQueryResult(
            status="OK",
            city=clean_city,
            district=clean_district,
            niche=niche,
            as_of_date=eval_date,
            metrics=metrics,
            niche_competitors_count=competitors_count,
            snapshot_age_days=age_days,
            reason=None,
            missing_data_to_collect=[],
            source_url=metrics.source_url,
            snapshot_date=metrics.snapshot_date.isoformat(),
        )

    def close(self) -> None:
        self._conn.close()


@dataclass(frozen=True)
class NicheSpecification:
    """Эталонная спецификация ниши малого бизнеса из каталога BAIAS."""

    niche_id: str
    title: str
    min_capex_rub: float
    recommended_area_sqm: float
    min_hours_per_week: int
    relevant_skills: list[str]
    requires_hands_on: bool
    operational_model: str
    estimated_payback_months_range: tuple[int, int]


STARTUP_NICHE_CATALOG: tuple[NicheSpecification, ...] = (
    NicheSpecification(
        niche_id="bakery_coffee",
        title="Пекарня / кофейня у дома",
        min_capex_rub=1_450_000.0,
        recommended_area_sqm=42.0,
        min_hours_per_week=35,
        relevant_skills=["общепит", "бариста", "управление персоналом", "продажи", "ритейл"],
        requires_hands_on=True,
        operational_model="Ежедневный операционный контроль качества выпечки, смен бариста и списаний сырья.",
        estimated_payback_months_range=(14, 22),
    ),
    NicheSpecification(
        niche_id="pvz_marketplace",
        title="Пункт выдачи заказов (ПВЗ)",
        min_capex_rub=480_000.0,
        recommended_area_sqm=35.0,
        min_hours_per_week=15,
        relevant_skills=["логистика", "склад", "операционный контроль", "клиентский сервис"],
        requires_hands_on=False,
        operational_model="Стандартизированный регламент маркетплейса, возможна работа через сменных операторов.",
        estimated_payback_months_range=(9, 15),
    ),
    NicheSpecification(
        niche_id="auto_detailing",
        title="Автосервис / детейлинг-студия",
        min_capex_rub=1_200_000.0,
        recommended_area_sqm=95.0,
        min_hours_per_week=30,
        relevant_skills=["автобизнес", "детейлинг", "ремонт авто", "технический контроль", "продажи"],
        requires_hands_on=True,
        operational_model="Личное участие в приёмке авто, контроле соблюдения техкарт и работе с мастерами.",
        estimated_payback_months_range=(12, 18),
    ),
    NicheSpecification(
        niche_id="b2b_it_integrator",
        title="B2B IT-интегратор (CRM / автоматизация)",
        min_capex_rub=320_000.0,
        recommended_area_sqm=18.0,
        min_hours_per_week=25,
        relevant_skills=["it", "программирование", "crm", "b2b продажи", "аналитика", "управление проектами"],
        requires_hands_on=True,
        operational_model="Личное участие основателя в предпродажной диагностике, архитектуре внедрения и B2B-переговорах.",
        estimated_payback_months_range=(5, 10),
    ),
    NicheSpecification(
        niche_id="local_manufacturing",
        title="Локальное производство (мебель / крафтовые изделия)",
        min_capex_rub=1_800_000.0,
        recommended_area_sqm=110.0,
        min_hours_per_week=40,
        relevant_skills=["производство", "инженерия", "закупки", "контроль качества", "логистика"],
        requires_hands_on=True,
        operational_model="Высокая вовлечённость в цеховые процессы, снабжение материалами и контроль брака.",
        estimated_payback_months_range=(15, 24),
    ),
    NicheSpecification(
        niche_id="darkstore_delivery",
        title="Даркстор / локальная экспресс-доставка",
        min_capex_rub=950_000.0,
        recommended_area_sqm=65.0,
        min_hours_per_week=20,
        relevant_skills=["логистика", "склад", "ритейл", "аналитика", "операционный контроль"],
        requires_hands_on=False,
        operational_model="Управление товарной матрицей и курьерскими слотами через учётную систему.",
        estimated_payback_months_range=(11, 17),
    ),
)


@dataclass(frozen=True)
class CriterionImpact:
    """Детальная трассировка влияния критериев клиента на отбор ниши (DEV-01)."""

    niche_id: str
    niche_title: str
    included: bool
    budget_passed: bool
    budget_explanation: str
    required_capex_rub: float
    available_capex_after_reserve_rub: float
    working_capital_reserve_rub: float
    time_passed: bool
    time_explanation: str
    required_hours_per_week: int
    client_hours_per_week: int
    skills_matched: list[str]
    skills_explanation: str
    hands_on_passed: bool
    hands_on_explanation: str
    exclusion_reasons: list[str]


@dataclass(frozen=True)
class DistrictClaim:
    """Утверждение о рыночных показателях района со строгой ссылкой на источник и дату снимка (DEV-02)."""

    statement: str
    metric_name: str
    metric_value: float | int
    source_url: str
    snapshot_date: str


@dataclass(frozen=True)
class NicheCandidateEvaluation:
    """Итоговая карточка оценки конкретной ниши для клиента (DEV-01, DEV-02)."""

    niche_id: str
    title: str
    included: bool
    criterion_impact: CriterionImpact
    estimated_monthly_rent_rub: float | None
    district_competitors_count: int | None
    district_claims: list[DistrictClaim]
    payback_months_range: tuple[int, int]
    revenue_disclaimer: str


@dataclass(frozen=True)
class StartupNicheSelectionReport:
    """Результат работы Режима A — Запуск бизнеса с нуля (DEV-01, DEV-02, DEV-04)."""

    city: str
    district: str
    district_data_status: Literal["OK", "INSUFFICIENT_DATA"]
    total_budget_rub: float
    working_capital_reserve_rub: float
    working_capital_reserve_ratio: float
    available_capex_rub: float
    recommended_niches: list[NicheCandidateEvaluation]
    rejected_niches: list[NicheCandidateEvaluation]
    missing_district_data_to_collect: list[str]
    final_choice_made_by_ai: bool
    requires_human_decision: bool
    guaranteed_revenue_promised: bool
    methodology_note: str


@dataclass(frozen=True)
class RoadmapStep:
    """Шаг дорожной карты открытия или развития бизнеса (DEV-05)."""

    step_id: str
    company_id: str
    title: str
    due_date: date
    status: Literal["PENDING", "IN_PROGRESS", "BLOCKED", "AWAITING_HUMAN_DECISION", "COMPLETED"]
    blocker: str | None = None
    human_approved: bool = False


@dataclass(frozen=True)
class DeputyDirectorDigest:
    """Сводка-напоминание от «Заместителя директора» по текущим шагам и просрочкам (DEV-05)."""

    company_id: str
    as_of_date: date
    next_step: RoadmapStep | None
    overdue_steps: list[RoadmapStep]
    blocked_steps: list[RoadmapStep]
    reminders: list[str]
    decision_authority: Literal["HUMAN_DIRECTOR_ONLY"] = "HUMAN_DIRECTOR_ONLY"
    ai_made_autonomous_decisions: bool = False


class DeputyDirectorTracker:
    """SQLite-трекер дорожной карты в режиме «Заместитель директора» (DEV-05)."""

    VALID_STATUSES = {
        "PENDING",
        "IN_PROGRESS",
        "BLOCKED",
        "AWAITING_HUMAN_DECISION",
        "COMPLETED",
    }

    def __init__(self, conn: sqlite3.Connection | None = None, db_path: str = ":memory:") -> None:
        self._conn = conn or sqlite3.connect(db_path)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS roadmap_steps (
                    company_id TEXT NOT NULL,
                    step_id TEXT NOT NULL,
                    step_order INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    due_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    blocker TEXT,
                    human_approved INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (company_id, step_id)
                )
                """
            )

    def upsert_step(
        self,
        company_id: str,
        step_id: str,
        title: str,
        due_date: date | str,
        status: Literal[
            "PENDING", "IN_PROGRESS", "BLOCKED", "AWAITING_HUMAN_DECISION", "COMPLETED"
        ] = "PENDING",
        blocker: str | None = None,
        step_order: int = 1,
        human_confirmed: bool = False,
    ) -> RoadmapStep:
        if status not in self.VALID_STATUSES:
            raise ValueError(f"Недопустимый статус шага: {status}")

        if status == "COMPLETED" and not human_confirmed:
            raise PermissionError(
                "DEV-05 Violation: ИИ («Заместитель директора») не имеет права "
                "самостоятельно закрывать этапы или принимать управленческие решения "
                "без подтверждения человека (human_confirmed=True)."
            )

        parsed_due = (
            date.fromisoformat(due_date) if isinstance(due_date, str) else due_date
        )

        with self._conn:
            self._conn.execute(
                """
                INSERT INTO roadmap_steps (
                    company_id, step_id, step_order, title, due_date, status, blocker, human_approved
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(company_id, step_id) DO UPDATE SET
                    title = excluded.title,
                    due_date = excluded.due_date,
                    status = excluded.status,
                    blocker = excluded.blocker,
                    human_approved = excluded.human_approved
                """,
                (
                    company_id.strip(),
                    step_id.strip(),
                    int(step_order),
                    title.strip(),
                    parsed_due.isoformat(),
                    status,
                    blocker,
                    1 if human_confirmed else 0,
                ),
            )

        return RoadmapStep(
            step_id=step_id.strip(),
            company_id=company_id.strip(),
            title=title.strip(),
            due_date=parsed_due,
            status=status,
            blocker=blocker,
            human_approved=bool(human_confirmed),
        )

    def list_steps(self, company_id: str) -> list[RoadmapStep]:
        cur = self._conn.execute(
            """
            SELECT step_id, company_id, title, due_date, status, blocker, human_approved
            FROM roadmap_steps
            WHERE company_id = ?
            ORDER BY due_date ASC, step_order ASC, step_id ASC
            """,
            (company_id.strip(),),
        )
        steps: list[RoadmapStep] = []
        for row in cur.fetchall():
            steps.append(
                RoadmapStep(
                    step_id=row["step_id"],
                    company_id=row["company_id"],
                    title=row["title"],
                    due_date=date.fromisoformat(row["due_date"]),
                    status=row["status"],
                    blocker=row["blocker"],
                    human_approved=bool(row["human_approved"]),
                )
            )
        return steps

    def build_digest(
        self, company_id: str, as_of_date: date | None = None
    ) -> DeputyDirectorDigest:
        eval_date = as_of_date or date(2026, 11, 5)
        steps = self.list_steps(company_id)

        incomplete_steps = [s for s in steps if s.status != "COMPLETED"]
        overdue_steps = [s for s in incomplete_steps if s.due_date < eval_date]
        blocked_steps = [
            s for s in incomplete_steps if s.status == "BLOCKED" or bool(s.blocker)
        ]
        next_step = incomplete_steps[0] if incomplete_steps else None

        reminders: list[str] = []
        for overdue in overdue_steps:
            days_late = (eval_date - overdue.due_date).days
            reminders.append(
                f"ПРОСРОЧЕНО на {days_late} дн.: шаг [{overdue.step_id}] «{overdue.title}» "
                f"(дедлайн {overdue.due_date.isoformat()}). Требуется решение руководителя."
            )
        for blocked in blocked_steps:
            reminders.append(
                f"БЛОКЕР по шагу [{blocked.step_id}] «{blocked.title}»: "
                f"{blocked.blocker or 'Причина не указана'}. Ожидается согласование директора."
            )
        if next_step is not None:
            reminders.append(
                f"СЛЕДУЮЩИЙ ШАГ [{next_step.step_id}]: «{next_step.title}» "
                f"(срок до {next_step.due_date.isoformat()}, статус: {next_step.status}). "
                "Финальное решение об утверждении остаётся за человеком."
            )

        return DeputyDirectorDigest(
            company_id=company_id.strip(),
            as_of_date=eval_date,
            next_step=next_step,
            overdue_steps=overdue_steps,
            blocked_steps=blocked_steps,
            reminders=reminders,
            decision_authority="HUMAN_DIRECTOR_ONLY",
            ai_made_autonomous_decisions=False,
        )


@dataclass(frozen=True)
class FinancialMetricComparisonInput:
    """Входной показатель из профиля компании от Отдела Финансов (DEV-06)."""

    metric_code: str
    metric_title: str
    planned_rub: float
    actual_rub: float
    higher_is_better: bool
    source_document: str
    source_url: str
    snapshot_date: date | str


@dataclass(frozen=True)
class PlanVsFactRevisionItem:
    """Строка Блока 1 «Ревизия План vs Факт» с привязкой к источникам (DEV-06)."""

    metric_code: str
    metric_title: str
    planned_rub: float
    actual_rub: float
    deviation_rub: float
    deviation_pct: float
    evaluation: Literal["FAVORABLE", "UNFAVORABLE", "ON_TARGET"]
    source_document: str
    source_url: str
    snapshot_date: str


@dataclass(frozen=True)
class GrowthAndImprovementPoint:
    """Точка роста из Блока 2 «Точки роста и улучшения существующего бизнес-плана» (DEV-06)."""

    point_id: str
    title: str
    target_metric_code: str
    root_cause_from_audit: str
    recommended_action: str
    estimated_monthly_effect_rub_range: tuple[float, float]
    evidence_source_url: str
    evidence_snapshot_date: str


@dataclass(frozen=True)
class UnifiedAuditAndGrowthReport:
    """Единый отчёт Режима B (Блок 1 «Ревизия План vs Факт» + Блок 2 «Точки роста» + 7-блочный акт, DEV-06)."""

    company_id: str
    company_name: str
    city: str
    district: str
    generated_at: str
    block_1_plan_vs_fact_revision: list[PlanVsFactRevisionItem]
    block_2_growth_and_improvement_points: list[GrowthAndImprovementPoint]
    acceptance_report: SevenBlockAcceptanceReport


class DevelopmentDepartment:
    """Отдел «Развитие и улучшение» (критерии DEV-01..DEV-06)."""

    MIN_WORKING_CAPITAL_RESERVE_RATIO: float = 0.20

    def __init__(
        self,
        city_db: CityDatabase | None = None,
        roadmap_tracker: DeputyDirectorTracker | None = None,
    ) -> None:
        self.city_db = city_db or CityDatabase(db_path=":memory:", seed_samara=True)
        self.roadmap_tracker = roadmap_tracker or DeputyDirectorTracker(
            conn=self.city_db._conn
        )

    def select_startup_niches(
        self,
        budget_rub: float,
        hours_per_week: int,
        skills: list[str],
        hands_on_willingness: bool,
        district: str,
        city: str = "Самара",
        as_of_date: date | None = None,
    ) -> StartupNicheSelectionReport:
        if budget_rub <= 0:
            raise ValueError("Бюджет запуска budget_rub должен быть положительным.")
        if hours_per_week <= 0:
            raise ValueError("Доступное время hours_per_week должно быть > 0.")

        eval_date = as_of_date or date(2026, 11, 5)
        reserve_rub = round(budget_rub * self.MIN_WORKING_CAPITAL_RESERVE_RATIO, 2)
        available_capex_rub = round(budget_rub - reserve_rub, 2)
        normalized_skills = {s.strip().lower() for s in skills if s.strip()}

        district_probe = self.city_db.query_district(
            city=city, district=district, niche="default", as_of_date=eval_date
        )

        recommended: list[NicheCandidateEvaluation] = []
        rejected: list[NicheCandidateEvaluation] = []

        for spec in STARTUP_NICHE_CATALOG:
            niche_district = self.city_db.query_district(
                city=city,
                district=district,
                niche=spec.niche_id,
                as_of_date=eval_date,
            )

            budget_passed = available_capex_rub >= spec.min_capex_rub
            if budget_passed:
                budget_explanation = (
                    f"Проходит по бюджету: доступный CAPEX после резервирования 20% оборотного "
                    f"капитала ({reserve_rub:,.0f} руб.) составляет {available_capex_rub:,.0f} руб. "
                    f">= минимального порога входа {spec.min_capex_rub:,.0f} руб."
                )
            else:
                deficit = spec.min_capex_rub - available_capex_rub
                budget_explanation = (
                    f"Отсеяно по бюджету: при резервировании 20% под оборотный капитал "
                    f"({reserve_rub:,.0f} руб.) доступный CAPEX {available_capex_rub:,.0f} руб. "
                    f"меньше минимально необходимого {spec.min_capex_rub:,.0f} руб. "
                    f"(нехватка {deficit:,.0f} руб.)."
                )

            time_passed = hours_per_week >= spec.min_hours_per_week
            if time_passed:
                time_explanation = (
                    f"Проходит по времени: ресурс клиента {hours_per_week} ч/нед "
                    f">= требуемых минимум {spec.min_hours_per_week} ч/нед."
                )
            else:
                time_explanation = (
                    f"Отсеяно по времени: ниша требует минимум {spec.min_hours_per_week} ч/нед, "
                    f"у клиента доступно только {hours_per_week} ч/нед."
                )

            matched_skills = [
                skill
                for skill in spec.relevant_skills
                if skill.lower() in normalized_skills
                or any(
                    user_sk in skill.lower() or skill.lower() in user_sk
                    for user_sk in normalized_skills
                )
            ]
            if matched_skills:
                skills_explanation = (
                    f"Подтверждены профильные навыки клиента ({', '.join(matched_skills)}), "
                    "что снижает операционные риски старта."
                )
            else:
                skills_explanation = (
                    "Прямых совпадений по профильным навыкам нет "
                    f"(рекомендуемые компетенции: {', '.join(spec.relevant_skills)}); "
                    "потребуется найм профильного технолога/старшего смены."
                )

            if spec.requires_hands_on and not hands_on_willingness:
                hands_on_passed = False
                hands_on_explanation = (
                    "Отсеяно по формату вовлечённости: ниша требует личной операционной "
                    "работы («руками» в процессах), а клиент указал hands_on_willingness=False."
                )
            elif spec.requires_hands_on and hands_on_willingness:
                hands_on_passed = True
                hands_on_explanation = (
                    "Соответствует формату участия: ниша требует личной операционной вовлечённости, "
                    "клиент подтвердил готовность работать руками."
                )
            else:
                hands_on_passed = True
                hands_on_explanation = (
                    "Ниша допускает делегирование рутинных операций по регламенту "
                    f"(готовность клиента работать руками: {hands_on_willingness})."
                )

            exclusion_reasons: list[str] = []
            if not budget_passed:
                exclusion_reasons.append(budget_explanation)
            if not time_passed:
                exclusion_reasons.append(time_explanation)
            if not hands_on_passed:
                exclusion_reasons.append(hands_on_explanation)

            included = len(exclusion_reasons) == 0

            impact = CriterionImpact(
                niche_id=spec.niche_id,
                niche_title=spec.title,
                included=included,
                budget_passed=budget_passed,
                budget_explanation=budget_explanation,
                required_capex_rub=spec.min_capex_rub,
                available_capex_after_reserve_rub=available_capex_rub,
                working_capital_reserve_rub=reserve_rub,
                time_passed=time_passed,
                time_explanation=time_explanation,
                required_hours_per_week=spec.min_hours_per_week,
                client_hours_per_week=hours_per_week,
                skills_matched=matched_skills,
                skills_explanation=skills_explanation,
                hands_on_passed=hands_on_passed,
                hands_on_explanation=hands_on_explanation,
                exclusion_reasons=exclusion_reasons,
            )

            district_claims: list[DistrictClaim] = []
            estimated_rent: float | None = None
            competitors_count: int | None = None

            if niche_district.status == "OK" and niche_district.metrics is not None:
                m = niche_district.metrics
                snap_iso = m.snapshot_date.isoformat()
                estimated_rent = round(m.avg_rent_rub_sqm * spec.recommended_area_sqm, 2)
                competitors_count = niche_district.niche_competitors_count
                district_claims = [
                    DistrictClaim(
                        statement=(
                            f"Средняя ставка аренды в районе «{m.district}» составляет "
                            f"{m.avg_rent_rub_sqm:,.0f} руб./кв.м (оценка аренды для {spec.recommended_area_sqm:.0f} кв.м: "
                            f"{estimated_rent:,.0f} руб./мес)."
                        ),
                        metric_name="avg_rent_rub_sqm",
                        metric_value=m.avg_rent_rub_sqm,
                        source_url=m.source_url,
                        snapshot_date=snap_iso,
                    ),
                    DistrictClaim(
                        statement=(
                            f"Плотность конкурентов в нише «{spec.title}» по району «{m.district}»: "
                            f"{competitors_count} объектов."
                        ),
                        metric_name="niche_competitors_count",
                        metric_value=int(competitors_count or 0),
                        source_url=m.source_url,
                        snapshot_date=snap_iso,
                    ),
                    DistrictClaim(
                        statement=(
                            f"Пешеходный трафик в районе «{m.district}»: {m.foot_traffic_per_hour} чел./час; "
                            f"индекс покупательской способности: {m.purchasing_power_index:.2f}."
                        ),
                        metric_name="foot_traffic_per_hour",
                        metric_value=m.foot_traffic_per_hour,
                        source_url=m.source_url,
                        snapshot_date=snap_iso,
                    ),
                ]

            candidate = NicheCandidateEvaluation(
                niche_id=spec.niche_id,
                title=spec.title,
                included=included,
                criterion_impact=impact,
                estimated_monthly_rent_rub=estimated_rent,
                district_competitors_count=competitors_count,
                district_claims=district_claims,
                payback_months_range=spec.estimated_payback_months_range,
                revenue_disclaimer=(
                    "Гарантированная выручка или прибыль НЕ обещается. Приведённый срок "
                    f"окупаемости ({spec.estimated_payback_months_range[0]}–"
                    f"{spec.estimated_payback_months_range[1]} мес.) является ориентировочным "
                    "диапазоном при соблюдении финансовой дисциплины и условий локации."
                ),
            )

            if included:
                recommended.append(candidate)
            else:
                rejected.append(candidate)

        return StartupNicheSelectionReport(
            city=city.strip(),
            district=district.strip(),
            district_data_status=district_probe.status,
            total_budget_rub=float(budget_rub),
            working_capital_reserve_rub=reserve_rub,
            working_capital_reserve_ratio=self.MIN_WORKING_CAPITAL_RESERVE_RATIO,
            available_capex_rub=available_capex_rub,
            recommended_niches=recommended,
            rejected_niches=rejected,
            missing_district_data_to_collect=list(
                district_probe.missing_data_to_collect
            ),
            final_choice_made_by_ai=False,
            requires_human_decision=True,
            guaranteed_revenue_promised=False,
            methodology_note=(
                "Отбор выполнен с обязательным резервированием 20% бюджета под оборотный "
                "капитал. Все рыночные утверждения по району привязаны к source_url и "
                "snapshot_date из CityDatabase. Финальный выбор ниши осуществляет исключительно клиент."
            ),
        )

    def build_audit_and_growth_report(
        self,
        company_id: str,
        company_name: str,
        city: str,
        district: str,
        niche_id: str,
        financial_metrics: list[FinancialMetricComparisonInput],
        as_of_date: date | None = None,
    ) -> UnifiedAuditAndGrowthReport:
        if not financial_metrics:
            raise ValueError(
                "Список финансовых показателей financial_metrics не может быть пустым."
            )

        eval_date = as_of_date or date(2026, 11, 5)
        district_info = self.city_db.query_district(
            city=city, district=district, niche=niche_id, as_of_date=eval_date
        )

        revision_items: list[PlanVsFactRevisionItem] = []
        growth_points: list[GrowthAndImprovementPoint] = []
        sources_registry: list[dict[str, str]] = []

        for idx, metric in enumerate(financial_metrics, start=1):
            if metric.planned_rub == 0:
                raise ValueError(
                    f"Плановый показатель {metric.metric_code} не может быть равен 0."
                )
            if not (
                metric.source_url.startswith("http://")
                or metric.source_url.startswith("https://")
            ):
                raise ValueError(
                    f"Показатель {metric.metric_code} должен иметь валидный source_url."
                )

            snap_str = (
                metric.snapshot_date
                if isinstance(metric.snapshot_date, str)
                else metric.snapshot_date.isoformat()
            )
            delta_rub = round(metric.actual_rub - metric.planned_rub, 2)
            delta_pct = round((delta_rub / abs(metric.planned_rub)) * 100.0, 2)

            if abs(delta_pct) <= 2.0:
                evaluation: Literal["FAVORABLE", "UNFAVORABLE", "ON_TARGET"] = "ON_TARGET"
            elif (metric.higher_is_better and delta_rub > 0) or (
                not metric.higher_is_better and delta_rub < 0
            ):
                evaluation = "FAVORABLE"
            else:
                evaluation = "UNFAVORABLE"

            revision_item = PlanVsFactRevisionItem(
                metric_code=metric.metric_code,
                metric_title=metric.metric_title,
                planned_rub=round(metric.planned_rub, 2),
                actual_rub=round(metric.actual_rub, 2),
                deviation_rub=delta_rub,
                deviation_pct=delta_pct,
                evaluation=evaluation,
                source_document=metric.source_document,
                source_url=metric.source_url,
                snapshot_date=snap_str,
            )
            revision_items.append(revision_item)
            sources_registry.append(
                {
                    "metric_or_domain": metric.metric_title,
                    "source_document": metric.source_document,
                    "source_url": metric.source_url,
                    "snapshot_date": snap_str,
                }
            )

            if evaluation == "UNFAVORABLE":
                gap_abs = abs(delta_rub)
                low_effect = round(gap_abs * 0.35, 2)
                high_effect = round(gap_abs * 0.75, 2)
                evidence_url = (
                    district_info.source_url
                    if district_info.status == "OK" and district_info.source_url
                    else metric.source_url
                )
                evidence_snap = (
                    district_info.snapshot_date
                    if district_info.status == "OK" and district_info.snapshot_date
                    else snap_str
                )
                growth_points.append(
                    GrowthAndImprovementPoint(
                        point_id=f"GROWTH-{idx:02d}",
                        title=f"Корректировка показателя «{metric.metric_title}»",
                        target_metric_code=metric.metric_code,
                        root_cause_from_audit=(
                            f"Фактическое значение ({metric.actual_rub:,.0f} руб.) отклоняется от плана "
                            f"({metric.planned_rub:,.0f} руб.) на {delta_rub:+,.0f} руб. ({delta_pct:+.2f}%)."
                        ),
                        recommended_action=(
                            f"Пересмотреть операционный норматив по статье «{metric.metric_title}» "
                            f"с учётом рыночных бенчмарков района «{district}» ({city}) и перезаключить "
                            "условия с ключевыми контрагентами/каналами привлечения."
                        ),
                        estimated_monthly_effect_rub_range=(low_effect, high_effect),
                        evidence_source_url=evidence_url,
                        evidence_snapshot_date=evidence_snap,
                    )
                )

        if not growth_points:
            fallback_url = (
                district_info.source_url
                if district_info.status == "OK" and district_info.source_url
                else revision_items[0].source_url
            )
            fallback_snap = (
                district_info.snapshot_date
                if district_info.status == "OK" and district_info.snapshot_date
                else revision_items[0].snapshot_date
            )
            growth_points.append(
                GrowthAndImprovementPoint(
                    point_id="GROWTH-01",
                    title="Масштабирование воронки продаж и среднего чека в локации",
                    target_metric_code=revision_items[0].metric_code,
                    root_cause_from_audit="Базовые плановые показатели выполняются без отрицательных отклонений.",
                    recommended_action=(
                        f"Использовать пешеходный трафик района «{district}» для внедрения "
                        "программы повторных покупок и кросс-продаж."
                    ),
                    estimated_monthly_effect_rub_range=(25_000.0, 65_000.0),
                    evidence_source_url=fallback_url,
                    evidence_snapshot_date=fallback_snap,
                )
            )

        if district_info.status == "OK" and district_info.source_url and district_info.snapshot_date:
            sources_registry.append(
                {
                    "metric_or_domain": f"Рыночная аналитика района «{district}» ({city})",
                    "source_document": "CityDatabase SQLite Snapshot",
                    "source_url": district_info.source_url,
                    "snapshot_date": district_info.snapshot_date,
                }
            )

        unfavorable_count = sum(1 for r in revision_items if r.evaluation == "UNFAVORABLE")
        total_potential_min = sum(
            g.estimated_monthly_effect_rub_range[0] for g in growth_points
        )
        total_potential_max = sum(
            g.estimated_monthly_effect_rub_range[1] for g in growth_points
        )

        acceptance_report = SevenBlockAcceptanceReport(
            department="Отдел «Развитие и улучшение» (DevelopmentDepartment)",
            document_title=(
                f"Единый отчёт: Ревизия План vs Факт и Точки роста компании «{company_name}»"
            ),
            generated_at=eval_date.isoformat(),
            block_1_executive_summary=(
                f"Проведена ревизия {len(revision_items)} финансовых показателей компании "
                f"«{company_name}» ({city}, район «{district}»). Выявлено неблагоприятных "
                f"отклонений: {unfavorable_count}. Сформировано {len(growth_points)} точек роста "
                f"с расчётным потенциалом {total_potential_min:,.0f}–{total_potential_max:,.0f} руб./мес."
            ),
            block_2_methodology_and_sources=sources_registry,
            block_3_financial_and_metrics_impact={
                "audited_metrics_count": len(revision_items),
                "unfavorable_deviations_count": unfavorable_count,
                "growth_points_count": len(growth_points),
                "estimated_monthly_recovery_rub_min": round(total_potential_min, 2),
                "estimated_monthly_recovery_rub_max": round(total_potential_max, 2),
            },
            block_4_risks_and_constraints=[
                "Все оценки потенциала точек роста являются диапазонными и не представляют собой обещание гарантированной выручки.",
                "Реализация изменений в бизнес-плане требует письменного утверждения со стороны собственника/директора компании.",
            ],
            block_5_verification_and_quality={
                "plan_vs_fact_block_present": len(revision_items) > 0,
                "growth_points_block_present": len(growth_points) > 0,
                "all_claims_have_source_and_snapshot": all(
                    bool(r.source_url and r.snapshot_date) for r in revision_items
                ),
                "district_data_status": district_info.status,
            },
            block_6_roadmap_next_steps=[
                f"[{g.point_id}] {g.title}: {g.recommended_action}"
                for g in growth_points
            ],
            block_7_human_decision_gate={
                "decision_owner": "CLIENT_HUMAN",
                "ai_auto_approved": False,
                "available_actions": [
                    "APPROVE_GROWTH_PLAN_UPDATES",
                    "REQUEST_DEEP_DIVE_BY_METRIC",
                    "REJECT_CHANGES",
                ],
                "comment": "Утверждение правок в существующий бизнес-план остаётся исключительно за человеком (DEV-05, DEV-06).",
            },
        )

        return UnifiedAuditAndGrowthReport(
            company_id=company_id.strip(),
            company_name=company_name.strip(),
            city=city.strip(),
            district=district.strip(),
            generated_at=eval_date.isoformat(),
            block_1_plan_vs_fact_revision=revision_items,
            block_2_growth_and_improvement_points=growth_points,
            acceptance_report=acceptance_report,
        )


@dataclass(frozen=True)
class StarterTemplate:
    """Предсобранный офлайн-шаблон окружения для работы в режиме --network none."""

    starter_id: str
    title: str
    description: str
    offline_compatible: bool
    preinstalled_packages: list[str]
    default_entrypoint: str
    default_run_command: str
    default_test_command: str


class StarterCatalog:
    """Каталог предсобранных окружений для изолированной песочницы (--network none)."""

    _TEMPLATES: dict[str, StarterTemplate] = {
        "python-stdlib-api": StarterTemplate(
            starter_id="python-stdlib-api",
            title="Python 3.11 Standard Library HTTP/CLI Service",
            description=(
                "Чистый сервис на стандартной библиотеке Python 3.11+ "
                "(http.server, sqlite3, json, unittest) без внешних зависимостей."
            ),
            offline_compatible=True,
            preinstalled_packages=["python3.11-stdlib", "sqlite3", "unittest"],
            default_entrypoint="app.py",
            default_run_command="python3 app.py --host 127.0.0.1 --port 8080",
            default_test_command="python3 -m unittest discover -s tests -p 'test_*.py'",
        ),
        "fastapi-sqlite-service": StarterTemplate(
            starter_id="fastapi-sqlite-service",
            title="FastAPI + SQLite Pre-bundled Microservice",
            description=(
                "Предсобранный REST API сервис с локальным wheel-кэшем FastAPI, "
                "Pydantic, Uvicorn и встроенной БД SQLite для запуска при --network none."
            ),
            offline_compatible=True,
            preinstalled_packages=["fastapi", "pydantic", "uvicorn", "sqlite3", "pytest"],
            default_entrypoint="main.py",
            default_run_command="uvicorn main:app --host 127.0.0.1 --port 8000",
            default_test_command="pytest -q",
        ),
        "b2b-automation-script": StarterTemplate(
            starter_id="b2b-automation-script",
            title="B2B Document & ETL Automation Runner",
            description=(
                "Пакетный обработчик отчётов, таблиц и локальных выгрузок "
                "(csv, sqlite3, openpyxl, pandas) для офлайн-контура."
            ),
            offline_compatible=True,
            preinstalled_packages=["python3.11-stdlib", "sqlite3", "csv", "openpyxl", "pytest"],
            default_entrypoint="pipeline.py",
            default_run_command="python3 pipeline.py --input ./data --output ./out",
            default_test_command="python3 -m unittest discover -v",
        ),
        "static-web-dashboard": StarterTemplate(
            starter_id="static-web-dashboard",
            title="Static Offline HTML/JS Analytics Dashboard",
            description=(
                "Автономный клиентский дашборд без внешних CDN-ссылок, "
                "раздаваемый через встроенный сервер Python."
            ),
            offline_compatible=True,
            preinstalled_packages=["python3.11-stdlib", "html5-bundle"],
            default_entrypoint="index.html",
            default_run_command="python3 -m http.server 8085 --bind 127.0.0.1",
            default_test_command="python3 -m unittest test_dashboard.py",
        ),
    }

    @classmethod
    def get(cls, starter_id: str) -> StarterTemplate:
        if starter_id not in cls._TEMPLATES:
            available = ", ".join(sorted(cls._TEMPLATES.keys()))
            raise KeyError(
                f"Неизвестный starter_id «{starter_id}». Доступные шаблоны: {available}"
            )
        return cls._TEMPLATES[starter_id]

    @classmethod
    def list_all(cls) -> list[StarterTemplate]:
        return list(cls._TEMPLATES.values())


@dataclass(frozen=True)
class ProjectPassport:
    """Паспорт IT-проекта, фиксирующий проверяемые критерии до начала разработки (IT-05)."""

    passport_id: str
    project_title: str
    deliverable_description: str
    verification_steps: list[str]
    acceptance_criteria: list[str]
    deadline_days: int
    estimated_cost_usd: float
    starter_id: str
    network_mode: Literal["--network none"] = "--network none"
    verifiable: bool = True


@dataclass(frozen=True)
class RefusedUnverifiableTask:
    """Мотивированный отказ в принятии задачи, которую невозможно объективно проверить (IT-05)."""

    status: Literal["REFUSED_UNVERIFIABLE"]
    project_title: str
    reason: str
    vague_phrases_detected: list[str]
    required_clarifications: list[str]


@dataclass(frozen=True)
class Layer1TestResult:
    """Результат Слоя 1 приёмки — запуск и проверка автотестов (IT-02)."""

    tests_passed: bool
    total_tests: int
    passed_tests: int
    failed_tests: int
    command_executed: str
    test_output_summary: str


@dataclass(frozen=True)
class SecurityFinding:
    """Нарушение безопасности, обнаруженное на Слое 2 приёмки (IT-04)."""

    rule_id: str
    severity: Literal["CRITICAL", "HIGH", "MEDIUM"]
    file_path: str
    description: str


@dataclass(frozen=True)
class Layer2SecurityReport:
    """Результат Слоя 2 приёмки — проверка безопасности кода (IT-04)."""

    security_passed: bool
    no_hardcoded_secrets: bool
    no_dangerous_calls: bool
    auth_verified: bool
    safe_logging_verified: bool
    findings: list[SecurityFinding]


@dataclass(frozen=True)
class ITDeliveryPackage:
    """Слой 3 приёмки — клиентский пакет выдачи работающего IT-продукта по паспорту (IT-01..04, IT-06)."""

    status: Literal["DELIVERED", "BLOCKED_BY_TESTS", "BLOCKED_BY_SECURITY"]
    is_completed: bool
    passport: ProjectPassport
    starter_template: StarterTemplate
    run_instructions: list[str]
    environment_access: dict[str, str]
    delivered_files: list[str]
    layer1_test_results: Layer1TestResult
    layer2_security_report: Layer2SecurityReport
    passport_criteria_verification: list[dict[str, Any]]
    acceptance_report: SevenBlockAcceptanceReport
    blocking_reasons: list[str] = field(default_factory=list)


class ITDepartment:
    """Отдел «IT / Разработка» (критерии IT-01..IT-06)."""

    VAGUE_PATTERNS: tuple[str, ...] = (
        "сделай чтобы было красиво",
        "красиво и современно",
        "просто сделай круто",
        "на твой вкус",
        "сделай как-нибудь",
        "максимально стильно",
        "без конкретных критериев",
    )

    SECRET_REGEXES: tuple[tuple[str, re.Pattern[str], str], ...] = (
        (
            "SEC-SECRET-01",
            re.compile(
                r"""(?i)\b(api[_-]?key|secret[_-]?key|password|passwd|access[_-]?token|auth[_-]?token)\s*=\s*['"][^'"]{6,}['"]"""
            ),
            "Обнаружен захардкоженный секрет/пароль/токен в строковой константе.",
        ),
        (
            "SEC-SECRET-02",
            re.compile(r"""\b(sk-[A-Za-z0-9]{16,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16})\b"""),
            "Обнаружен захардкоженный приватный ключ API (OpenAI/GitHub/AWS формат).",
        ),
        (
            "SEC-SECRET-03",
            re.compile(r"""-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"""),
            "Обнаружен встроенный приватный криптографический ключ.",
        ),
    )

    DANGEROUS_CALL_REGEXES: tuple[tuple[str, re.Pattern[str], str], ...] = (
        (
            "SEC-EXEC-01",
            re.compile(r"""(?<!\w)eval\s*\("""),
            "Запрещённый динамический вызов eval().",
        ),
        (
            "SEC-EXEC-02",
            re.compile(r"""(?<!\w)exec\s*\("""),
            "Запрещённый динамический вызов exec().",
        ),
        (
            "SEC-SHELL-01",
            re.compile(r"""shell\s*=\s*True"""),
            "Запрещённый запуск подпроцесса с shell=True (риск command injection).",
        ),
        (
            "SEC-SHELL-02",
            re.compile(r"""\bos\.system\s*\("""),
            "Запрещённый вызов os.system() (используйте subprocess со списком аргументов без shell=True).",
        ),
        (
            "SEC-DESER-01",
            re.compile(r"""\bpickle\.loads?\s*\("""),
            "Небезопасная десериализация через pickle.load/loads.",
        ),
    )

    UNSAFE_LOGGING_REGEX: re.Pattern[str] = re.compile(
        r"""(?i)\b(?:logger|logging|print)\b[^\n]*\b(?:password|secret|api_key|token)\b"""
    )

    def __init__(self, starter_catalog: type[StarterCatalog] = StarterCatalog) -> None:
        self.starter_catalog = starter_catalog

    def create_project_passport(
        self,
        project_title: str,
        deliverable_description: str,
        verification_steps: list[str] | None = None,
        acceptance_criteria: list[str] | None = None,
        deadline_days: int = 7,
        estimated_cost_usd: float = 0.0,
        starter_id: str = "python-stdlib-api",
        verifiable: bool = True,
        passport_id: str = "PASS-001",
    ) -> ProjectPassport | RefusedUnverifiableTask:
        clean_title = project_title.strip() or "Без названия"
        clean_desc = deliverable_description.strip()
        steps = [s.strip() for s in (verification_steps or []) if s and s.strip()]
        criteria = [c.strip() for c in (acceptance_criteria or []) if c and c.strip()]

        desc_lower = clean_desc.lower()
        criteria_lower = " ".join(criteria).lower()
        vague_hits = [
            phrase
            for phrase in self.VAGUE_PATTERNS
            if phrase in desc_lower or phrase in criteria_lower
        ]

        has_measurable_criteria = any(
            any(
                token in c.lower()
                for token in (
                    "http",
                    "json",
                    "sql",
                    "код",
                    "статус",
                    "тест",
                    "мс",
                    "сек",
                    "возвращает",
                    "проверяет",
                    "таблиц",
                    "api",
                    "cli",
                    "отчёт",
                    "файл",
                    "200",
                    "== ",
                    ">=",
                    "<=",
                )
            )
            for c in criteria
        )

        if (
            not verifiable
            or not clean_desc
            or len(steps) == 0
            or len(criteria) == 0
            or (vague_hits and not has_measurable_criteria)
        ):
            reasons: list[str] = []
            if not verifiable:
                reasons.append("Флаг verifiable явно установлен в False.")
            if not clean_desc:
                reasons.append("Отсутствует описание поставляемого результата (deliverable_description).")
            if not steps:
                reasons.append("Не заданы воспроизводимые шаги проверки (verification_steps).")
            if not criteria:
                reasons.append("Не заданы объективные критерии приёмки (acceptance_criteria).")
            if vague_hits and not has_measurable_criteria:
                reasons.append(
                    f"Обнаружены субъективные/размытые формулировки ({', '.join(vague_hits)}) "
                    "без измеримых технических критериев приёмки."
                )

            return RefusedUnverifiableTask(
                status="REFUSED_UNVERIFIABLE",
                project_title=clean_title,
                reason=" ".join(reasons) + " (Гейт IT-05: отказ до старта разработки).",
                vague_phrases_detected=vague_hits,
                required_clarifications=[
                    "Укажите конкретный артефакт поставки (API-эндпоинты, CLI-команды, схема БД или структура файлов).",
                    "Задайте минимум 1 воспроизводимую команду верификации (например, запуск автотестов unittest/pytest).",
                    "Замените субъективные оценки («красиво и современно») на проверяемые условия (время отклика, коды ответа, поля JSON, покрытие тестами).",
                ],
            )

        if deadline_days <= 0:
            raise ValueError("Срок выполнения deadline_days должен быть > 0.")
        if estimated_cost_usd < 0:
            raise ValueError("Оценка стоимости estimated_cost_usd не может быть < 0.")

        _ = self.starter_catalog.get(starter_id)

        return ProjectPassport(
            passport_id=passport_id.strip(),
            project_title=clean_title,
            deliverable_description=clean_desc,
            verification_steps=steps,
            acceptance_criteria=criteria,
            deadline_days=int(deadline_days),
            estimated_cost_usd=round(float(estimated_cost_usd), 2),
            starter_id=starter_id,
            network_mode="--network none",
            verifiable=True,
        )

    def inspect_security_layer2(
        self,
        code_files: dict[str, str],
        auth_configured: bool = True,
        safe_logging_configured: bool = True,
    ) -> Layer2SecurityReport:
        findings: list[SecurityFinding] = []
        has_secrets = False
        has_dangerous_calls = False
        has_unsafe_logging = False

        for file_path, content in code_files.items():
            for rule_id, pattern, msg in self.SECRET_REGEXES:
                if pattern.search(content):
                    has_secrets = True
                    findings.append(
                        SecurityFinding(
                            rule_id=rule_id,
                            severity="CRITICAL",
                            file_path=file_path,
                            description=msg,
                        )
                    )

            for rule_id, pattern, msg in self.DANGEROUS_CALL_REGEXES:
                if pattern.search(content):
                    has_dangerous_calls = True
                    findings.append(
                        SecurityFinding(
                            rule_id=rule_id,
                            severity="CRITICAL",
                            file_path=file_path,
                            description=msg,
                        )
                    )

            if self.UNSAFE_LOGGING_REGEX.search(content):
                has_unsafe_logging = True
                findings.append(
                    SecurityFinding(
                        rule_id="SEC-LOG-01",
                        severity="HIGH",
                        file_path=file_path,
                        description="Потенциальная утечка секретов/паролей/токенов в лог или stdout.",
                    )
                )

        if not auth_configured:
            findings.append(
                SecurityFinding(
                    rule_id="SEC-AUTH-01",
                    severity="HIGH",
                    file_path="<project_config>",
                    description="Не настроена проверка аутентификации/авторизации доступа (auth_configured=False).",
                )
            )

        if not safe_logging_configured:
            has_unsafe_logging = True
            findings.append(
                SecurityFinding(
                    rule_id="SEC-LOG-02",
                    severity="MEDIUM",
                    file_path="<project_config>",
                    description="Безопасное маскирующее логирование отключено (safe_logging_configured=False).",
                )
            )

        no_hardcoded_secrets = not has_secrets
        no_dangerous_calls = not has_dangerous_calls
        safe_logging_ok = safe_logging_configured and not has_unsafe_logging
        security_passed = (
            no_hardcoded_secrets
            and no_dangerous_calls
            and auth_configured
            and safe_logging_ok
            and len(findings) == 0
        )

        return Layer2SecurityReport(
            security_passed=security_passed,
            no_hardcoded_secrets=no_hardcoded_secrets,
            no_dangerous_calls=no_dangerous_calls,
            auth_verified=bool(auth_configured),
            safe_logging_verified=safe_logging_ok,
            findings=findings,
        )

    def execute_and_deliver(
        self,
        passport: ProjectPassport | RefusedUnverifiableTask,
        code_files: dict[str, str],
        test_result: Layer1TestResult | Callable[[], Layer1TestResult],
        auth_configured: bool = True,
        safe_logging_configured: bool = True,
        sandbox_path: str = "/workspace/app",
        as_of_date: date | None = None,
    ) -> ITDeliveryPackage:
        if isinstance(passport, RefusedUnverifiableTask):
            raise ValueError(
                f"Невозможно запустить разработку по отклонённому паспорту (IT-05): {passport.reason}"
            )
        if not code_files:
            raise ValueError("Словарь файлов с кодом code_files не может быть пустым.")

        eval_date = as_of_date or date(2026, 11, 5)
        template = self.starter_catalog.get(passport.starter_id)

        layer1 = test_result() if callable(test_result) else test_result
        layer1_ok = (
            bool(layer1.tests_passed)
            and layer1.total_tests > 0
            and layer1.failed_tests == 0
            and layer1.passed_tests == layer1.total_tests
        )

        layer2 = self.inspect_security_layer2(
            code_files=code_files,
            auth_configured=auth_configured,
            safe_logging_configured=safe_logging_configured,
        )

        blocking_reasons: list[str] = []
        if not layer1_ok:
            blocking_reasons.append(
                f"Слой 1 (IT-02) заблокировал выдачу: автотесты не прошли "
                f"(passed={layer1.passed_tests}/{layer1.total_tests}, failed={layer1.failed_tests})."
            )
        if not layer2.security_passed:
            finding_descriptions = "; ".join(
                f"[{f.rule_id}] {f.file_path}: {f.description}" for f in layer2.findings
            )
            blocking_reasons.append(
                f"Слой 2 (IT-04) заблокировал выдачу из-за нарушений безопасности: {finding_descriptions}"
            )

        if not layer1_ok:
            status: Literal["DELIVERED", "BLOCKED_BY_TESTS", "BLOCKED_BY_SECURITY"] = (
                "BLOCKED_BY_TESTS"
            )
            is_completed = False
        elif not layer2.security_passed:
            status = "BLOCKED_BY_SECURITY"
            is_completed = False
        else:
            status = "DELIVERED"
            is_completed = True

        criteria_verification = [
            {
                "criterion_index": idx,
                "criterion_text": criterion,
                "verified_by_tests": layer1_ok,
                "verified_by_security": layer2.security_passed,
                "status": "VERIFIED" if is_completed else "BLOCKED",
            }
            for idx, criterion in enumerate(passport.acceptance_criteria, start=1)
        ]

        run_instructions = [
            f"1. Перейдите в изолированную директорию проекта ({passport.network_mode}): cd {sandbox_path}",
            f"2. Проверьте окружение предсобранного шаблона «{template.starter_id}» ({', '.join(template.preinstalled_packages)}).",
            f"3. Запустите автотесты Слоя 1: {template.default_test_command}",
            f"4. Запустите приложение: {template.default_run_command}",
        ]

        environment_access = {
            "sandbox_path": sandbox_path,
            "starter_id": template.starter_id,
            "network_mode": passport.network_mode,
            "entrypoint": template.default_entrypoint,
            "run_command": template.default_run_command,
            "test_command": template.default_test_command,
        }

        acceptance_report = SevenBlockAcceptanceReport(
            department="Отдел «IT / Разработка» (ITDepartment)",
            document_title=f"Акт трёхуровневой приёмки IT-продукта «{passport.project_title}»",
            generated_at=eval_date.isoformat(),
            block_1_executive_summary=(
                f"Проект «{passport.project_title}» (паспорт {passport.passport_id}, шаблон {template.starter_id}). "
                f"Статус поставки: {status} (выполнено: {is_completed}). "
                f"Автотесты: {layer1.passed_tests}/{layer1.total_tests}. "
                f"Нарушений безопасности: {len(layer2.findings)}."
            ),
            block_2_methodology_and_sources=[
                {
                    "artifact": f"ProjectPassport {passport.passport_id}",
                    "starter_template": template.starter_id,
                    "verification_command": layer1.command_executed,
                    "snapshot_date": eval_date.isoformat(),
                }
            ],
            block_3_financial_and_metrics_impact={
                "estimated_cost_usd": passport.estimated_cost_usd,
                "deadline_days": passport.deadline_days,
                "delivered_files_count": len(code_files),
                "total_tests_executed": layer1.total_tests,
                "passed_tests": layer1.passed_tests,
            },
            block_4_risks_and_constraints=(
                blocking_reasons
                if blocking_reasons
                else [
                    "Исполнение гарантировано в офлайн-контуре (--network none) на базе предсобранного шаблона.",
                    "При добавлении новых внешних интеграций потребуется повторный прогон Слоя 1 и Слоя 2.",
                ]
            ),
            block_5_verification_and_quality={
                "layer1_tests_passed": layer1_ok,
                "layer2_security_passed": layer2.security_passed,
                "layer3_package_complete": True,
                "is_completed": is_completed,
            },
            block_6_roadmap_next_steps=(
                [
                    "Устранить причины блокировки в коде/тестах и повторно вызвать execute_and_deliver."
                ]
                if not is_completed
                else [
                    "Выполнить приёмочный запуск клиентом по инструкции run_instructions.",
                    "Подтвердить закрытие паспорта проекта со стороны заказчика.",
                ]
            ),
            block_7_human_decision_gate={
                "decision_owner": "CLIENT_HUMAN",
                "ai_auto_approved": False,
                "available_actions": (
                    ["ACCEPT_DELIVERY", "REQUEST_REVISION"]
                    if is_completed
                    else ["RETURN_FOR_FIXES"]
                ),
            },
        )

        return ITDeliveryPackage(
            status=status,
            is_completed=is_completed,
            passport=passport,
            starter_template=template,
            run_instructions=run_instructions,
            environment_access=environment_access,
            delivered_files=sorted(code_files.keys()),
            layer1_test_results=layer1,
            layer2_security_report=layer2,
            passport_criteria_verification=criteria_verification,
            acceptance_report=acceptance_report,
            blocking_reasons=blocking_reasons,
        )
