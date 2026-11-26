"""Unit tests for BAIAS Core Platform Module (v1.3, Stage 1)."""

from __future__ import annotations

import unittest

from ai_dev_company.baias_core import (
    AcceptanceActValidationError,
    ArtifactRecord,
    BAIASPlatform,
    CompanyFact,
    DecisionRecord,
    DemoDepartmentStub,
    DepartmentAcceptanceAct,
    FactNotFoundError,
    GuidingQuestionsRegistry,
    GuidingQuestionsValidationError,
    HumanApprovalRequiredError,
    MODE_DESCRIPTIONS,
    Mode,
    RequestOverwriteForbiddenError,
    SubscriptionCalculator,
    SubscriptionConfigError,
    UndeclaredAgentError,
    UnverifiedProfileChangeError,
)


class TestModesAndSwitching(unittest.TestCase):
    """Tests for APP-01 and APP-03: Modes and non-destructive mode switching."""

    def setUp(self) -> None:
        self.platform = BAIASPlatform(db_path=":memory:")
        self.company_id = "comp-001"
        self.platform.register_company(
            company_id=self.company_id,
            name="ООО АльфаТех",
            initial_mode=Mode.A_STARTUP,
            departments=["development", "finance", "it"],
        )

    def tearDown(self) -> None:
        self.platform.close()

    def test_all_four_modes_have_descriptions(self) -> None:
        expected_modes = {
            Mode.A_STARTUP,
            Mode.B_AUDIT,
            Mode.C_SOFTWARE,
            Mode.ASSISTANT_CYCLE,
        }
        self.assertEqual(set(Mode), expected_modes)
        for mode in Mode:
            self.assertTrue(mode.title.strip())
            self.assertTrue(mode.description.strip())
            self.assertIn(mode, MODE_DESCRIPTIONS)

    def test_mode_switching_preserves_departments_profile_and_artifacts(self) -> None:
        fact = CompanyFact(
            fact_id="fact-rev-2026",
            company_id=self.company_id,
            category="finance",
            label="Среднемесячная выручка",
            value=4_500_000,
            unit="RUB",
            period="2026-Q1",
            source_type="ОПиУ",
            source_ref="pnl_2026_q1.xlsx!B12",
            snapshot_date="2026-04-01",
            verified_by_user=True,
        )
        self.platform.add_or_update_fact(fact)

        card = self.platform.create_request_card(
            request_id="req-1",
            company_id=self.company_id,
            verbatim_text="Запустить новое B2B направление и проверить рентабельность.",
        )
        stub = DemoDepartmentStub(department_id="development", is_demo=False)
        stub.execute_task(
            self.platform.gateway,
            card,
            task_id="task-100",
        )

        decision = DecisionRecord(
            decision_id="dec-1",
            company_id=self.company_id,
            title="Утверждение бюджета запуска",
            decision_text="Утвердить стартовый бюджет 1.5 млн руб.",
            author="Генеральный директор",
        )
        self.platform.record_decision(decision)

        for target_mode in (Mode.B_AUDIT, Mode.C_SOFTWARE, Mode.ASSISTANT_CYCLE):
            switched = self.platform.switch_company_mode(self.company_id, target_mode)
            self.assertEqual(switched, target_mode)
            self.assertEqual(self.platform.db.get_company_mode(self.company_id), target_mode)

            self.assertEqual(
                self.platform.db.get_active_departments(self.company_id),
                ["development", "finance", "it"],
            )
            facts = self.platform.db.list_facts(self.company_id)
            self.assertEqual(len(facts), 1)
            self.assertEqual(facts[0].value, 4_500_000)

            artifacts = self.platform.db.list_artifacts(self.company_id)
            self.assertEqual(len(artifacts), 1)
            self.assertEqual(artifacts[0].task_id, "task-100")

            decisions = self.platform.db.list_decisions(self.company_id)
            self.assertEqual(len(decisions), 1)
            self.assertEqual(decisions[0].decision_id, "dec-1")

        history = self.platform.db.get_mode_history(self.company_id)
        self.assertEqual(len(history), 4)


class TestImmutableRequestCard(unittest.TestCase):
    """Tests for APP-02: Immutable RequestCard and overwrite protection."""

    def setUp(self) -> None:
        self.platform = BAIASPlatform(db_path=":memory:")
        self.company_id = "comp-req"

    def tearDown(self) -> None:
        self.platform.close()

    def test_verbatim_text_stored_exactly_and_frozen(self) -> None:
        raw_text = "  Хочу   сократить издержки на 17.5% без увольнения ИТ-отдела! \n Срочно. "
        card = self.platform.create_request_card("req-01", self.company_id, raw_text)
        self.assertEqual(card.verbatim_text, raw_text)
        self.assertTrue(card.verify_integrity())

        loaded = self.platform.db.get_request_card("req-01")
        self.assertEqual(loaded.verbatim_text, raw_text)
        self.assertEqual(loaded.version, 1)

        with self.assertRaises(Exception):
            card.verbatim_text = "Изменённый текст"  # type: ignore[misc]

    def test_overwrite_without_consent_raises_error(self) -> None:
        card = self.platform.create_request_card(
            "req-02", self.company_id, "Исходная формулировка клиента"
        )
        with self.assertRaises(RequestOverwriteForbiddenError):
            card.update_verbatim("Новая формулировка", client_explicit_consent=False)

        with self.assertRaises(RequestOverwriteForbiddenError):
            self.platform.update_request_card(
                "req-02",
                "Новая формулировка",
                client_explicit_consent=False,
            )

    def test_overwrite_with_explicit_consent_succeeds_and_tracks_previous(self) -> None:
        original = "Исходная формулировка задачи v1"
        updated_text = "Уточнённая клиентом формулировка задачи v2"
        self.platform.create_request_card("req-03", self.company_id, original)

        updated_card = self.platform.update_request_card(
            "req-03",
            updated_text,
            client_explicit_consent=True,
        )
        self.assertEqual(updated_card.verbatim_text, updated_text)
        self.assertEqual(updated_card.previous_verbatim_text, original)
        self.assertEqual(updated_card.version, 2)
        self.assertTrue(updated_card.verify_integrity())


class TestThreeLayerMemory(unittest.TestCase):
    """Tests for CORE-06, DATA-02, FIN-03, DEL-03: 3-Layer SQLite Memory."""

    def setUp(self) -> None:
        self.platform = BAIASPlatform(db_path=":memory:")
        self.company_id = "comp-mem"

    def tearDown(self) -> None:
        self.platform.close()

    def test_layer1_unverified_fact_raises_error(self) -> None:
        unverified_fact = CompanyFact(
            fact_id="f-unverified",
            company_id=self.company_id,
            category="finance",
            label="Чистая прибыль",
            value=900_000,
            unit="RUB",
            period="2026-03",
            source_type="Гипотеза агента",
            source_ref="agent_estimate",
            snapshot_date="2026-03-31",
            verified_by_user=False,
        )
        with self.assertRaises(UnverifiedProfileChangeError):
            self.platform.add_or_update_fact(unverified_fact)

        with self.assertRaises(FactNotFoundError):
            self.platform.db.get_fact("f-unverified")

    def test_layer1_verified_fact_update_and_explain_fact(self) -> None:
        fact = CompanyFact(
            fact_id="f-ebitda",
            company_id=self.company_id,
            category="finance",
            label="EBITDA",
            value=12_400_000,
            unit="RUB",
            period="2025",
            source_type="Бухгалтерская отчётность",
            source_ref="Отчёт о финансовых результатах 2025, стр. 2300",
            snapshot_date="2026-01-25",
            verified_by_user=True,
        )
        self.platform.add_or_update_fact(fact)

        unverified_update = CompanyFact(
            fact_id="f-ebitda",
            company_id=self.company_id,
            category="finance",
            label="EBITDA",
            value=99_000_000,
            unit="RUB",
            period="2025",
            source_type="Случайная оценка",
            source_ref="none",
            snapshot_date="2026-02-01",
            verified_by_user=False,
        )
        with self.assertRaises(UnverifiedProfileChangeError):
            self.platform.add_or_update_fact(unverified_update)

        info = self.platform.explain_fact("f-ebitda")
        self.assertEqual(info["value"], 12_400_000)
        self.assertEqual(info["unit"], "RUB")
        self.assertEqual(info["source_type"], "Бухгалтерская отчётность")
        self.assertEqual(info["source_ref"], "Отчёт о финансовых результатах 2025, стр. 2300")
        self.assertEqual(info["snapshot_date"], "2026-01-25")
        self.assertTrue(info["verified_by_user"])
        self.assertIn("EBITDA", info["explanation"])
        self.assertIn("2026-01-25", info["explanation"])

    def test_layer2_artifacts_and_demo_isolation(self) -> None:
        demo_art = ArtifactRecord(
            artifact_id="art-demo-1",
            company_id=self.company_id,
            department_id="finance",
            task_id="t-demo",
            title="Демо финмодель",
            content="Пример расчёта для демонстрации",
            is_demo=True,
        )
        prod_art = ArtifactRecord(
            artifact_id="art-prod-1",
            company_id=self.company_id,
            department_id="finance",
            task_id="t-prod",
            title="Рабочая финмодель компании",
            content="Расчёт на основе подтверждённых фактов",
            is_demo=False,
        )
        self.platform.db.save_artifact(demo_art)
        self.platform.db.save_artifact(prod_art)

        all_artifacts = self.platform.db.list_artifacts(self.company_id, include_demo=True)
        self.assertEqual(len(all_artifacts), 2)

        real_only = self.platform.db.list_artifacts(self.company_id, include_demo=False)
        self.assertEqual(len(real_only), 1)
        self.assertEqual(real_only[0].artifact_id, "art-prod-1")
        self.assertFalse(real_only[0].is_demo)

    def test_layer3_decision_records(self) -> None:
        dec = DecisionRecord(
            decision_id="dec-101",
            company_id=self.company_id,
            title="Переход на АУСН",
            decision_text="Остаться на УСН 15% до конца налогового периода.",
            author="Собственник бизнеса",
            decided_at="2026-03-15T10:30:00+00:00",
            related_task_id="task-tax-01",
        )
        self.platform.record_decision(dec)
        decisions = self.platform.db.list_decisions(self.company_id)
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0].author, "Собственник бизнеса")
        self.assertEqual(decisions[0].decided_at, "2026-03-15T10:30:00+00:00")


class TestGuidingQuestionsRegistry(unittest.TestCase):
    """Tests for OQ-3: GuidingQuestionsRegistry and answer validator."""

    def setUp(self) -> None:
        self.registry = GuidingQuestionsRegistry()

    def test_question_structure_per_department(self) -> None:
        self.assertEqual(
            self.registry.get_question_codes("development"),
            ("D-1", "D-2", "D-3", "D-4", "D-5"),
        )
        self.assertEqual(
            self.registry.get_question_codes("finance"),
            ("F-1", "F-2", "F-3", "F-4", "F-5"),
        )
        self.assertEqual(
            self.registry.get_question_codes("accounting"),
            ("A-1", "A-2", "A-3", "A-4"),
        )
        self.assertEqual(
            self.registry.get_question_codes("it"),
            ("I-1", "I-2", "I-3", "I-4"),
        )

    def test_valid_and_invalid_answers(self) -> None:
        valid_it_answers = {
            "I-1": "Bitrix24, 1С:Предприятие 8.3, Telegram",
            "I-2": "Ручной перенос заявок из CRM в 1С",
            "I-3": "Хранение ПДн на серверах в РФ (152-ФЗ), ежедневный бэкап",
            "I-4": "Приходящий системный администратор на аутсорсе",
        }
        res = self.registry.validate_answers("it", valid_it_answers, strict=True)
        self.assertTrue(res.is_valid)
        self.assertEqual(res.missing_codes, ())
        self.assertEqual(res.empty_codes, ())

        invalid_acc_answers = {
            "A-1": "ООО на УСН Доходы минус расходы 15%",
            "A-2": "   ",
            "A-4": "1С:Бухгалтерия 3.0, требований нет",
            "A-99": "Лишний ответ",
        }
        res_bad = self.registry.validate_answers("accounting", invalid_acc_answers, strict=False)
        self.assertFalse(res_bad.is_valid)
        self.assertEqual(res_bad.missing_codes, ("A-3",))
        self.assertEqual(res_bad.empty_codes, ("A-2",))
        self.assertEqual(res_bad.unknown_codes, ("A-99",))

        with self.assertRaises(GuidingQuestionsValidationError):
            self.registry.validate_answers("accounting", invalid_acc_answers, strict=True)


class TestDepartmentGateway(unittest.TestCase):
    """Tests for CORE-01..04 and CORE-07: DepartmentGateway and DemoDepartmentStub."""

    def setUp(self) -> None:
        self.platform = BAIASPlatform(db_path=":memory:", max_agents_without_approval=5)
        self.company_id = "comp-gw"
        self.card = self.platform.create_request_card(
            request_id="req-gw-1",
            company_id=self.company_id,
            verbatim_text="Провести аудит ИТ и финансов перед масштабированием сети.",
        )

    def tearDown(self) -> None:
        self.platform.close()

    def test_demo_department_stub_end_to_end_core01(self) -> None:
        stub = DemoDepartmentStub(department_id="development", is_demo=True)
        submission = stub.execute_task(
            self.platform.gateway,
            self.card,
            task_id="task-stub-1",
            next_recipient="CEO",
        )
        self.assertEqual(submission.department_id, "development")
        self.assertTrue(submission.artifact.is_demo)
        self.assertEqual(
            submission.acceptance_act.verbatim_task,
            self.card.verbatim_text,
        )
        declared = self.platform.gateway.list_declared_agents("task-stub-1")
        self.assertEqual(len(declared), 1)
        self.assertTrue(declared[0].spawned)

    def test_rejects_submission_without_or_incomplete_acceptance_act_core07(self) -> None:
        artifact = ArtifactRecord(
            artifact_id="art-bad-1",
            company_id=self.company_id,
            department_id="finance",
            task_id="task-bad",
            title="Отчёт без акта",
            content="Текст отчёта",
        )
        with self.assertRaises(AcceptanceActValidationError):
            self.platform.gateway.submit_deliverable(
                task_id="task-bad",
                company_id=self.company_id,
                department_id="finance",
                artifact=artifact,
                acceptance_act=None,
            )

        incomplete_act = DepartmentAcceptanceAct(
            verbatim_task=self.card.verbatim_text,
            interpreted_task="Рассчитать точку безубыточности",
            steps_taken=["Шаг 1"],
            data_sources_used=["CompanyFact:f1"],
            checks_passed=["Сверка баланса"],
            limitations_and_unchecked=[],
            verdict="ГОТОВО",
            next_recipient="CEO",
        )
        with self.assertRaises(AcceptanceActValidationError):
            self.platform.gateway.submit_deliverable(
                task_id="task-bad",
                company_id=self.company_id,
                department_id="finance",
                artifact=artifact,
                acceptance_act=incomplete_act,
            )

    def test_agent_declaration_and_threshold_control_core02_core03(self) -> None:
        with self.assertRaises(UndeclaredAgentError):
            self.platform.gateway.spawn_agent("non-existent-declaration")

        task_id = "task-many-agents"
        for i in range(1, 6):
            decl = self.platform.gateway.declare_agent(
                task_id=task_id,
                department_id="it",
                agent_role=f"agent_{i}",
                purpose=f"Подзадача #{i}",
                estimated_cost_usd=0.02 * i,
            )
            self.assertEqual(decl.task_id, task_id)

        self.assertEqual(self.platform.gateway.get_task_agent_count(task_id), 5)

        with self.assertRaises(HumanApprovalRequiredError):
            self.platform.gateway.declare_agent(
                task_id=task_id,
                department_id="it",
                agent_role="agent_6",
                purpose="Сверхлимитная подзадача",
                estimated_cost_usd=0.10,
            )

        self.platform.gateway.grant_human_approval_for_agents(task_id, approved=True)
        decl_6 = self.platform.gateway.declare_agent(
            task_id=task_id,
            department_id="it",
            agent_role="agent_6",
            purpose="Сверхлимитная подзадача (одобрена)",
            estimated_cost_usd=0.10,
        )
        self.assertEqual(self.platform.gateway.get_task_agent_count(task_id), 6)
        spawned_6 = self.platform.gateway.spawn_agent(decl_6.declaration_id)
        self.assertTrue(spawned_6.spawned)

    def test_joint_task_between_multiple_departments_core04(self) -> None:
        task_id = "task-joint-01"
        joint = self.platform.gateway.create_joint_task(
            task_id=task_id,
            company_id=self.company_id,
            verbatim_task=self.card.verbatim_text,
            lead_department="finance",
            participant_departments=["accounting", "it"],
        )
        self.assertFalse(joint.is_ready_for_consolidation)

        lead_art = ArtifactRecord(
            artifact_id="art-joint-lead",
            company_id=self.company_id,
            department_id="finance",
            task_id=task_id,
            title="Сводный финансово-технический отчёт",
            content="Консолидированный результат отделов Финансы, Бухгалтерия и IT.",
        )
        lead_act = DepartmentAcceptanceAct(
            verbatim_task=self.card.verbatim_text,
            interpreted_task="Свести отчёты бухгалтерии и ИТ в единый финплан",
            steps_taken=["Получены отчёты участников", "Сведён бюджет"],
            data_sources_used=["Отчёт бухгалтерии", "Отчёт ИТ"],
            checks_passed=["Сходимость итогов"],
            limitations_and_unchecked=["Курсовые разницы не хеджировались"],
            verdict="ПРИНЯТО",
            next_recipient="CEO",
        )
        with self.assertRaises(AcceptanceActValidationError):
            self.platform.gateway.finalize_joint_task(
                task_id=task_id,
                lead_artifact=lead_art,
                lead_acceptance_act=lead_act,
            )

        acc_stub = DemoDepartmentStub(department_id="accounting", is_demo=False)
        it_stub = DemoDepartmentStub(department_id="it", is_demo=False)

        acc_stub.execute_task(
            self.platform.gateway,
            self.card,
            task_id=task_id,
            next_recipient="finance",
        )
        self.assertFalse(joint.is_ready_for_consolidation)

        it_stub.execute_task(
            self.platform.gateway,
            self.card,
            task_id=task_id,
            next_recipient="finance",
        )
        self.assertTrue(joint.is_ready_for_consolidation)

        final_sub = self.platform.gateway.finalize_joint_task(
            task_id=task_id,
            lead_artifact=lead_art,
            lead_acceptance_act=lead_act,
        )
        self.assertEqual(final_sub.department_id, "finance")
        self.assertEqual(joint.consolidated_submission, final_sub)


class TestSubscriptionCalculator(unittest.TestCase):
    """Tests for MON-01 and MON-02: Subscription constructor pricing and discounts."""

    def test_single_department_no_discount(self) -> None:
        quote = SubscriptionCalculator.calculate(["development"], include_server=True)
        self.assertEqual(quote.departments_base_rub, 3900)
        self.assertEqual(quote.discount_percent, 0)
        self.assertEqual(quote.discount_amount_rub, 0)
        self.assertEqual(quote.departments_discounted_rub, 3900)
        self.assertEqual(quote.server_rental_rub, 2500)
        self.assertEqual(quote.total_monthly_rub, 6400)

    def test_two_departments_10_percent_discount(self) -> None:
        quote = SubscriptionCalculator.calculate(["development", "finance"])
        self.assertEqual(quote.departments_base_rub, 7800)
        self.assertEqual(quote.discount_percent, 10)
        self.assertEqual(quote.discount_amount_rub, 780)
        self.assertEqual(quote.departments_discounted_rub, 7020)
        self.assertEqual(quote.server_rental_rub, 2500)
        self.assertEqual(quote.total_monthly_rub, 9520)

    def test_three_departments_15_percent_discount(self) -> None:
        quote = SubscriptionCalculator.calculate(["development", "finance", "it"])
        self.assertEqual(quote.departments_base_rub, 12700)
        self.assertEqual(quote.discount_percent, 15)
        self.assertEqual(quote.discount_amount_rub, 1905)
        self.assertEqual(quote.departments_discounted_rub, 10795)
        self.assertEqual(quote.total_monthly_rub, 13295)

    def test_four_departments_25_percent_discount(self) -> None:
        quote = SubscriptionCalculator.calculate(
            ["Развитие", "IT", "Финансы", "Бухгалтерия"],
            server_rental_rub=2500,
        )
        self.assertEqual(quote.departments_base_rub, 17600)
        self.assertEqual(quote.discount_percent, 25)
        self.assertEqual(quote.discount_amount_rub, 4400)
        self.assertEqual(quote.departments_discounted_rub, 13200)
        self.assertEqual(quote.server_rental_rub, 2500)
        self.assertEqual(quote.total_monthly_rub, 15700)

    def test_invalid_server_rental_or_department_raises_error(self) -> None:
        with self.assertRaises(SubscriptionConfigError):
            SubscriptionCalculator.calculate(["development"], server_rental_rub=1500)

        with self.assertRaises(SubscriptionConfigError):
            SubscriptionCalculator.calculate(["unknown_dept"])

        with self.assertRaises(SubscriptionConfigError):
            SubscriptionCalculator.calculate([])


if __name__ == "__main__":
    unittest.main(verbosity=2)
