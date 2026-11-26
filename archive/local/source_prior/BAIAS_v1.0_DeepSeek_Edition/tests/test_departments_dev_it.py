"""Unit-тесты для модуля departments_dev_it.py (BAIAS v1.3, Этапы 2 и 4)."""

from __future__ import annotations

from datetime import date
import unittest

from ai_dev_company.departments_dev_it import (
    CityDatabase,
    DeputyDirectorTracker,
    DevelopmentDepartment,
    FinancialMetricComparisonInput,
    ITDeliveryPackage,
    ITDepartment,
    Layer1TestResult,
    ProjectPassport,
    RefusedUnverifiableTask,
    StarterCatalog,
)


class TestDevelopmentDepartment(unittest.TestCase):
    """Тестирование Отдела «Развитие и улучшение» (DEV-01..DEV-06)."""

    def setUp(self) -> None:
        self.snapshot_date = date(2026, 10, 15)
        self.as_of_date = date(2026, 11, 5)
        self.city_db = CityDatabase(
            db_path=":memory:",
            seed_samara=True,
            default_snapshot_date=self.snapshot_date,
        )
        self.dev_dept = DevelopmentDepartment(city_db=self.city_db)

    def tearDown(self) -> None:
        self.city_db.close()

    def test_dev_02_03_04_city_database_samara_and_insufficient_data(self) -> None:
        for district_name in (
            "Ленинский",
            "Октябрьский",
            "Промышленный",
            "Самарский",
            "Советский",
        ):
            res = self.city_db.query_district(
                city="Самара",
                district=district_name,
                niche="bakery_coffee",
                as_of_date=self.as_of_date,
            )
            self.assertEqual(res.status, "OK")
            self.assertIsNotNone(res.metrics)
            self.assertIsNotNone(res.niche_competitors_count)
            self.assertTrue(res.source_url and res.source_url.startswith("https://"))
            self.assertEqual(res.snapshot_date, "2026-10-15")

        missing_res = self.city_db.query_district(
            city="Самара",
            district="Пустой район",
            niche="bakery_coffee",
            as_of_date=self.as_of_date,
        )
        self.assertEqual(missing_res.status, "INSUFFICIENT_DATA")
        self.assertIsNone(missing_res.metrics)
        self.assertIsNone(missing_res.niche_competitors_count)
        self.assertGreaterEqual(len(missing_res.missing_data_to_collect), 4)

        self.city_db.ingest_district_findings(
            city="Самара",
            district="Куйбышевский",
            avg_rent_rub_sqm=780.0,
            competitor_density_by_niche={"bakery_coffee": 4, "pvz_marketplace": 9},
            foot_traffic_per_hour=260,
            purchasing_power_index=0.84,
            source_url="https://samara-analytics.ru/market/2026-q4/kuibyshevsky",
            snapshot_date=date(2026, 11, 1),
            ttl_days=90,
        )
        ingested_res = self.city_db.query_district(
            city="Самара",
            district="Куйбышевский",
            niche="bakery_coffee",
            as_of_date=self.as_of_date,
        )
        self.assertEqual(ingested_res.status, "OK")
        self.assertIsNotNone(ingested_res.metrics)
        assert ingested_res.metrics is not None
        self.assertEqual(ingested_res.metrics.avg_rent_rub_sqm, 780.0)
        self.assertEqual(ingested_res.niche_competitors_count, 4)
        self.assertEqual(
            ingested_res.source_url,
            "https://samara-analytics.ru/market/2026-q4/kuibyshevsky",
        )

        expired_res = self.city_db.query_district(
            city="Самара",
            district="Ленинский",
            niche="bakery_coffee",
            as_of_date=date(2027, 2, 20),
        )
        self.assertEqual(expired_res.status, "INSUFFICIENT_DATA")
        self.assertIsNone(expired_res.metrics)
        self.assertGreater(expired_res.snapshot_age_days or 0, 90)
        self.assertTrue(len(expired_res.missing_data_to_collect) > 0)

    def test_dev_01_02_select_startup_niches_criteria_and_working_capital(self) -> None:
        report = self.dev_dept.select_startup_niches(
            budget_rub=1_500_000.0,
            hours_per_week=25,
            skills=["логистика", "аналитика"],
            hands_on_willingness=False,
            district="Октябрьский",
            city="Самара",
            as_of_date=self.as_of_date,
        )

        self.assertEqual(report.district_data_status, "OK")
        self.assertAlmostEqual(report.working_capital_reserve_rub, 300_000.0)
        self.assertAlmostEqual(report.available_capex_rub, 1_200_000.0)
        self.assertFalse(report.final_choice_made_by_ai)
        self.assertTrue(report.requires_human_decision)
        self.assertFalse(report.guaranteed_revenue_promised)

        rec_ids = {n.niche_id for n in report.recommended_niches}
        rej_ids = {n.niche_id for n in report.rejected_niches}
        self.assertIn("pvz_marketplace", rec_ids)
        self.assertIn("darkstore_delivery", rec_ids)
        self.assertIn("bakery_coffee", rej_ids)
        self.assertIn("auto_detailing", rej_ids)

        for candidate in report.recommended_niches:
            self.assertGreaterEqual(len(candidate.district_claims), 3)
            for claim in candidate.district_claims:
                self.assertTrue(claim.source_url.startswith("https://"))
                self.assertEqual(claim.snapshot_date, "2026-10-15")
            self.assertIn("НЕ обещается", candidate.revenue_disclaimer)

        bakery_eval = next(
            n for n in report.rejected_niches if n.niche_id == "bakery_coffee"
        )
        self.assertFalse(bakery_eval.criterion_impact.budget_passed)
        self.assertFalse(bakery_eval.criterion_impact.time_passed)
        self.assertFalse(bakery_eval.criterion_impact.hands_on_passed)
        self.assertEqual(len(bakery_eval.criterion_impact.exclusion_reasons), 3)

    def test_dev_05_deputy_director_tracker_reminders_and_human_gate(self) -> None:
        tracker: DeputyDirectorTracker = self.dev_dept.roadmap_tracker
        company_id = "COMP-SAMARA-01"

        tracker.upsert_step(
            company_id=company_id,
            step_id="STEP-01",
            title="Регистрация ИП и выбор УСН",
            due_date=date(2026, 10, 20),
            status="COMPLETED",
            step_order=1,
            human_confirmed=True,
        )
        tracker.upsert_step(
            company_id=company_id,
            step_id="STEP-02",
            title="Подписание договора аренды помещения в Октябрьском районе",
            due_date=date(2026, 11, 1),
            status="IN_PROGRESS",
            step_order=2,
        )
        tracker.upsert_step(
            company_id=company_id,
            step_id="STEP-03",
            title="Закупка стеллажей и сканеров штрихкодов",
            due_date=date(2026, 11, 12),
            status="BLOCKED",
            blocker="Ожидается согласование счёта от поставщика директором",
            step_order=3,
        )

        with self.assertRaises(PermissionError):
            tracker.upsert_step(
                company_id=company_id,
                step_id="STEP-02",
                title="Подписание договора аренды помещения в Октябрьском районе",
                due_date=date(2026, 11, 1),
                status="COMPLETED",
                human_confirmed=False,
            )

        digest = tracker.build_digest(
            company_id=company_id, as_of_date=self.as_of_date
        )
        self.assertEqual(digest.decision_authority, "HUMAN_DIRECTOR_ONLY")
        self.assertFalse(digest.ai_made_autonomous_decisions)
        self.assertIsNotNone(digest.next_step)
        assert digest.next_step is not None
        self.assertEqual(digest.next_step.step_id, "STEP-02")
        self.assertEqual(len(digest.overdue_steps), 1)
        self.assertEqual(digest.overdue_steps[0].step_id, "STEP-02")
        self.assertEqual(len(digest.blocked_steps), 1)
        self.assertEqual(digest.blocked_steps[0].step_id, "STEP-03")
        self.assertGreaterEqual(len(digest.reminders), 3)

    def test_dev_06_unified_audit_and_growth_report(self) -> None:
        metrics = [
            FinancialMetricComparisonInput(
                metric_code="REVENUE_MONTHLY",
                metric_title="Выручка за месяц",
                planned_rub=1_200_000.0,
                actual_rub=960_000.0,
                higher_is_better=True,
                source_document="Отчёт ОПиУ Финансового отдела №10",
                source_url="https://internal.baias.local/finance/pnl-2026-10",
                snapshot_date=date(2026, 10, 31),
            ),
            FinancialMetricComparisonInput(
                metric_code="RENT_COST",
                metric_title="Расходы на аренду помещения",
                planned_rub=85_000.0,
                actual_rub=102_000.0,
                higher_is_better=False,
                source_document="Договор субаренды и реестр платежей №10",
                source_url="https://internal.baias.local/finance/rent-2026-10",
                snapshot_date=date(2026, 10, 31),
            ),
        ]

        report = self.dev_dept.build_audit_and_growth_report(
            company_id="COMP-SAMARA-01",
            company_name="ООО Волжский ПВЗ",
            city="Самара",
            district="Промышленный",
            niche_id="pvz_marketplace",
            financial_metrics=metrics,
            as_of_date=self.as_of_date,
        )

        self.assertEqual(len(report.block_1_plan_vs_fact_revision), 2)
        rev_item = report.block_1_plan_vs_fact_revision[0]
        self.assertEqual(rev_item.deviation_rub, -240_000.0)
        self.assertEqual(rev_item.deviation_pct, -20.0)
        self.assertEqual(rev_item.evaluation, "UNFAVORABLE")
        self.assertEqual(
            rev_item.source_url, "https://internal.baias.local/finance/pnl-2026-10"
        )

        rent_item = report.block_1_plan_vs_fact_revision[1]
        self.assertEqual(rent_item.deviation_rub, 17_000.0)
        self.assertEqual(rent_item.deviation_pct, 20.0)
        self.assertEqual(rent_item.evaluation, "UNFAVORABLE")

        self.assertEqual(len(report.block_2_growth_and_improvement_points), 2)
        for point in report.block_2_growth_and_improvement_points:
            self.assertTrue(point.evidence_source_url.startswith("https://"))
            self.assertTrue(bool(point.evidence_snapshot_date))
            low, high = point.estimated_monthly_effect_rub_range
            self.assertGreater(high, low)
            self.assertGreater(low, 0)

        self.assertTrue(report.acceptance_report.is_complete())


class TestITDepartment(unittest.TestCase):
    """Тестирование Отдела «IT / Разработка» (IT-01..IT-06)."""

    def setUp(self) -> None:
        self.it_dept = ITDepartment()
        self.as_of_date = date(2026, 11, 5)

    def test_starter_catalog_contains_required_offline_templates(self) -> None:
        expected_ids = {
            "python-stdlib-api",
            "fastapi-sqlite-service",
            "b2b-automation-script",
            "static-web-dashboard",
        }
        templates = StarterCatalog.list_all()
        self.assertEqual({t.starter_id for t in templates}, expected_ids)
        for tmpl in templates:
            self.assertTrue(tmpl.offline_compatible)
            self.assertTrue(bool(tmpl.default_run_command))
            self.assertTrue(bool(tmpl.default_test_command))

    def test_it_05_project_passport_gate_refuses_unverifiable_tasks(self) -> None:
        refused_vague = self.it_dept.create_project_passport(
            project_title="Корпоративный портал",
            deliverable_description="Сделай чтобы было красиво и современно на твой вкус",
            verification_steps=["Посмотреть глазами"],
            acceptance_criteria=["Выглядит красиво и современно"],
            starter_id="static-web-dashboard",
        )
        self.assertIsInstance(refused_vague, RefusedUnverifiableTask)
        assert isinstance(refused_vague, RefusedUnverifiableTask)
        self.assertEqual(refused_vague.status, "REFUSED_UNVERIFIABLE")
        self.assertGreaterEqual(len(refused_vague.vague_phrases_detected), 1)
        self.assertGreaterEqual(len(refused_vague.required_clarifications), 3)

        refused_flag = self.it_dept.create_project_passport(
            project_title="Экспериментальный модуль",
            deliverable_description="REST API для расчёта скидок",
            verification_steps=["pytest -q"],
            acceptance_criteria=["Код ответа HTTP 200 и JSON со скидкой"],
            verifiable=False,
        )
        self.assertIsInstance(refused_flag, RefusedUnverifiableTask)

        valid_passport = self.it_dept.create_project_passport(
            project_title="Сервис учёта заявок ПВЗ",
            deliverable_description="HTTP API на базе SQLite для регистрации и выдачи заказов",
            verification_steps=[
                "python3 -m unittest discover -s tests -p 'test_*.py'",
                "Проверка кода ответа HTTP 200 на GET /health",
            ],
            acceptance_criteria=[
                "Эндпоинт POST /orders сохраняет заказ в таблицу orders SQLite и возвращает HTTP 201",
                "Эндпоинт GET /orders/{id} возвращает JSON со статусом заказа за < 50 мс",
            ],
            deadline_days=5,
            estimated_cost_usd=450.0,
            starter_id="python-stdlib-api",
        )
        self.assertIsInstance(valid_passport, ProjectPassport)
        assert isinstance(valid_passport, ProjectPassport)
        self.assertEqual(valid_passport.network_mode, "--network none")
        self.assertEqual(len(valid_passport.acceptance_criteria), 2)

    def test_it_02_layer1_failed_tests_block_delivery(self) -> None:
        passport = self.it_dept.create_project_passport(
            project_title="API расчёта маржинальности",
            deliverable_description="Модуль расчёта юнит-экономики заказа",
            verification_steps=["python3 -m unittest test_margin.py"],
            acceptance_criteria=["Функция calc_margin возвращает чистую маржу в JSON"],
            starter_id="python-stdlib-api",
        )
        assert isinstance(passport, ProjectPassport)

        clean_code = {
            "app.py": (
                "import os\n"
                "def calc_margin(revenue: float, cost: float) -> dict[str, float]:\n"
                "    return {'margin': revenue - cost}\n"
            )
        }
        failing_tests = Layer1TestResult(
            tests_passed=False,
            total_tests=4,
            passed_tests=3,
            failed_tests=1,
            command_executed="python3 -m unittest test_margin.py",
            test_output_summary="FAIL: test_negative_margin (AssertionError)",
        )

        package = self.it_dept.execute_and_deliver(
            passport=passport,
            code_files=clean_code,
            test_result=failing_tests,
            auth_configured=True,
            safe_logging_configured=True,
            as_of_date=self.as_of_date,
        )

        self.assertEqual(package.status, "BLOCKED_BY_TESTS")
        self.assertFalse(package.is_completed)
        self.assertGreaterEqual(len(package.blocking_reasons), 1)
        self.assertTrue(
            all(c["status"] == "BLOCKED" for c in package.passport_criteria_verification)
        )

    def test_it_04_layer2_security_violations_block_delivery(self) -> None:
        passport = self.it_dept.create_project_passport(
            project_title="Интегратор складских остатков",
            deliverable_description="CLI-скрипт синхронизации остатков в SQLite",
            verification_steps=["python3 -m unittest discover -v"],
            acceptance_criteria=["Таблица inventory содержит актуальные остатки SKU"],
            starter_id="b2b-automation-script",
        )
        assert isinstance(passport, ProjectPassport)

        insecure_code = {
            "pipeline.py": (
                "import subprocess\n"
                "API_KEY = 'sk-1234567890abcdef12345678'\n"
                "def run_sync(user_expr: str) -> None:\n"
                "    eval(user_expr)\n"
                "    subprocess.run('ls -la', shell=True)\n"
            )
        }
        passing_tests = Layer1TestResult(
            tests_passed=True,
            total_tests=5,
            passed_tests=5,
            failed_tests=0,
            command_executed="python3 -m unittest discover -v",
            test_output_summary="Ran 5 tests in 0.02s — OK",
        )

        package = self.it_dept.execute_and_deliver(
            passport=passport,
            code_files=insecure_code,
            test_result=passing_tests,
            auth_configured=True,
            safe_logging_configured=True,
            as_of_date=self.as_of_date,
        )

        self.assertEqual(package.status, "BLOCKED_BY_SECURITY")
        self.assertFalse(package.is_completed)
        self.assertFalse(package.layer2_security_report.security_passed)
        self.assertFalse(package.layer2_security_report.no_hardcoded_secrets)
        self.assertFalse(package.layer2_security_report.no_dangerous_calls)
        self.assertGreaterEqual(len(package.layer2_security_report.findings), 3)

    def test_it_01_03_06_full_3_layer_delivery_package_success(self) -> None:
        passport = self.it_dept.create_project_passport(
            project_title="Микросервис бронирования слотов автосервиса",
            deliverable_description="FastAPI + SQLite сервис записи клиентов по боксам",
            verification_steps=["pytest -q"],
            acceptance_criteria=[
                "POST /slots создаёт бронь в SQLite и возвращает HTTP 201",
                "GET /slots возвращает список свободных слотов в формате JSON",
            ],
            deadline_days=6,
            estimated_cost_usd=600.0,
            starter_id="fastapi-sqlite-service",
            passport_id="PASS-AUTO-77",
        )
        assert isinstance(passport, ProjectPassport)

        clean_code = {
            "main.py": (
                "import logging\n"
                "import os\n"
                "import sqlite3\n\n"
                "logger = logging.getLogger('booking_service')\n"
                "DB_PATH = os.environ.get('BOOKING_DB_PATH', ':memory:')\n\n"
                "def init_db() -> sqlite3.Connection:\n"
                "    conn = sqlite3.connect(DB_PATH)\n"
                "    conn.execute('CREATE TABLE IF NOT EXISTS slots (id INTEGER PRIMARY KEY, box INTEGER, time TEXT)')\n"
                "    logger.info('Database initialized successfully')\n"
                "    return conn\n"
            ),
            "tests/test_main.py": (
                "def test_slot_creation() -> None:\n"
                "    assert 1 + 1 == 2\n"
            ),
        }
        passing_tests = Layer1TestResult(
            tests_passed=True,
            total_tests=8,
            passed_tests=8,
            failed_tests=0,
            command_executed="pytest -q",
            test_output_summary="8 passed in 0.14s",
        )

        package: ITDeliveryPackage = self.it_dept.execute_and_deliver(
            passport=passport,
            code_files=clean_code,
            test_result=passing_tests,
            auth_configured=True,
            safe_logging_configured=True,
            sandbox_path="/workspace/booking_service",
            as_of_date=self.as_of_date,
        )

        self.assertEqual(package.status, "DELIVERED")
        self.assertTrue(package.is_completed)
        self.assertEqual(len(package.blocking_reasons), 0)
        self.assertTrue(package.layer1_test_results.tests_passed)
        self.assertTrue(package.layer2_security_report.security_passed)
        self.assertEqual(len(package.run_instructions), 4)
        self.assertEqual(
            package.environment_access["starter_id"], "fastapi-sqlite-service"
        )
        self.assertEqual(package.environment_access["network_mode"], "--network none")
        self.assertTrue(
            all(
                c["status"] == "VERIFIED"
                for c in package.passport_criteria_verification
            )
        )
        self.assertTrue(package.acceptance_report.is_complete())


if __name__ == "__main__":
    unittest.main(verbosity=2)
