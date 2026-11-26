"""Unit-тесты для модуля departments_fin_acc.py (BAIAS v1.3, Этапы 3 и 5)."""

from __future__ import annotations

import unittest

from ai_dev_company.departments_fin_acc import (
    AccountingAssistantDepartment,
    AccountingComplianceError,
    CashFlowCategorizer,
    DraftConsentGate,
    DraftConsentRequiredError,
    FinanceComplianceError,
    FinanceDepartment,
    ManualCashEntry,
    PrimaryDocRecord,
    StatementOperation,
    UpcomingObligation,
)


class TestFinanceDepartment(unittest.TestCase):
    """Тестирование Отдела «Финансы» (FIN-01..04, DATA-01..02)."""

    def setUp(self) -> None:
        self.fin = FinanceDepartment()
        self.ops = [
            StatementOperation("101", "2026-10-05", 500_000.0, "IN", "Оплата от покупателя по договору №1", 10),
            StatementOperation("102", "2026-10-10", 150_000.0, "OUT", "Выплата заработной платы за сентябрь", 13),
            StatementOperation("103", "2026-10-12", 80_000.0, "OUT", "Оплата аренды помещения за октябрь", 18),
            StatementOperation("104", "2026-10-15", 30_000.0, "OUT", "Единый налоговый платеж (ЕНП)", 22),
            StatementOperation("105", "2026-10-18", 90_000.0, "OUT", "Закупка сырья и материалов у поставщика", 27),
        ]

    def test_categorizer_all_categories(self) -> None:
        self.assertEqual(CashFlowCategorizer.categorize("Оплата по счёту за товар", "IN"), "revenue")
        self.assertEqual(CashFlowCategorizer.categorize("Заработная плата сотрудников", "OUT"), "payroll")
        self.assertEqual(CashFlowCategorizer.categorize("Аренда офиса", "OUT"), "rent")
        self.assertEqual(CashFlowCategorizer.categorize("Уплата налога УСН в ФНС", "OUT"), "taxes")
        self.assertEqual(CashFlowCategorizer.categorize("Реклама в Яндекс.Директ", "OUT"), "marketing")
        self.assertEqual(CashFlowCategorizer.categorize("Покупка станка (оборудование)", "OUT"), "capex")
        self.assertEqual(CashFlowCategorizer.categorize("Погашение основного долга по кредиту", "OUT"), "loan_service")

    def test_financial_model_metrics_and_explain_traceability(self) -> None:
        manual = [
            ManualCashEntry("cash-1", "2026-10-20", 40_000.0, "IN", "revenue", "Наличная выручка кассы", True)
        ]
        model = self.fin.build_financial_model(
            company_id="comp_samara_1",
            operations=self.ops,
            opening_balance=100_000.0,
            closing_balance=290_000.0,
            source_file="sber_oct.csv",
            snapshot_date="2026-10-31",
            manual_cash_entries=manual,
            unearned_advances=50_000.0,
        )

        self.assertEqual(model.metrics["total_revenue"].value, 540_000.0)
        self.assertEqual(model.metrics["operating_expenses"].value, 350_000.0)
        self.assertEqual(model.metrics["net_cash_flow"].value, 190_000.0)
        self.assertEqual(model.metrics["real_operating_profit_ex_advances"].value, 140_000.0)
        self.assertEqual(model.metrics["closing_cash"].value, 290_000.0)

        explained = model.explain_metric("total_revenue")
        self.assertIn("sber_oct.csv#row:10", explained["source_ref"])
        self.assertIn("manual:cash-1", explained["source_ref"])
        self.assertEqual(explained["snapshot_date"], "2026-10-31")
        self.assertTrue(explained["verified_by_user"])

    def test_cash_gap_detector_alerts_and_what_if_recalculation(self) -> None:
        obligations = [
            UpcomingObligation("ob-1", "2026-11-05", 200_000.0, "suppliers", "Оплата партии сырья"),
            UpcomingObligation("ob-2", "2026-11-10", 150_000.0, "payroll", "Выплата ФОТ"),
        ]
        base_model = self.fin.build_financial_model(
            company_id="comp_samara_1",
            operations=self.ops,
            opening_balance=100_000.0,
            closing_balance=250_000.0,
            upcoming_obligations=obligations,
        )
        # Исходящий остаток 250 000, обязательства на 350 000 -> кассовый разрыв -100 000 на 2026-11-10
        self.assertEqual(len(base_model.cash_gaps), 1)
        self.assertEqual(base_model.cash_gaps[0].date, "2026-11-10")
        self.assertEqual(base_model.cash_gaps[0].deficit_amount, 100_000.0)

        # Сценарий «Что если»: рост выручки на +25% (+125 000 ₽) полностью закрывает кассовый разрыв
        sim_growth = self.fin.recalculate_what_if(
            base_model,
            operations=self.ops,
            upcoming_obligations=obligations,
            revenue_change_pct=25.0,
        )
        self.assertEqual(sim_growth.diffs["total_revenue"].delta_rub, 125_000.0)
        self.assertEqual(sim_growth.new_cash_gaps_count, 0)

        # Стресс-сценарий: рост аренды на +10% и доп. ФОТ +50 000 ₽ углубляет дефицит
        sim_stress = self.fin.recalculate_what_if(
            base_model,
            operations=self.ops,
            upcoming_obligations=obligations,
            rent_change_pct=10.0,
            extra_payroll_rub=50_000.0,
        )
        self.assertEqual(sim_stress.diffs["rent_total"].delta_rub, 8_000.0)
        self.assertEqual(sim_stress.simulated_model.cash_gaps[-1].deficit_amount, 158_000.0)

    def test_fin04_neutrality_and_7_block_acceptance_act(self) -> None:
        model = self.fin.build_financial_model(
            company_id="comp_samara_1",
            operations=self.ops,
            opening_balance=100_000.0,
            closing_balance=250_000.0,
        )
        for req_key in (
            "verbatim_task",
            "interpreted_task",
            "steps_taken",
            "data_sources_used",
            "checks_passed",
            "limitations_and_unchecked",
            "verdict",
            "next_recipient",
        ):
            self.assertTrue(model.acceptance_act_dict.get(req_key))

        with self.assertRaises(FinanceComplianceError):
            FinanceDepartment.assert_compliant_finance_text("Рекомендуем взять кредит в банке.")


class TestAccountingAssistantDepartment(unittest.TestCase):
    """Тестирование Отдела «Бухгалтерия (ассистент)» (ACC-01..03, LOR-01..02)."""

    def setUp(self) -> None:
        self.gate = DraftConsentGate(db_path=":memory:")
        self.acc = AccountingAssistantDepartment(consent_gate=self.gate)
        self.ops = [
            StatementOperation("10", "2026-10-05", 300_000.0, "IN", "Оплата по договору №10", 12, "7707083893"),
            StatementOperation("11", "2026-10-12", 100_000.0, "OUT", "Оплата по счёту №20 за аренду", 19, "6315000001"),
            StatementOperation("12", "2026-10-18", 50_000.0, "OUT", "Оплата хостинга без закрывающего акта", 25, "7736207543"),
        ]

    def test_reconcile_finds_all_discrepancy_types_and_unchecked_items(self) -> None:
        docs = [
            PrimaryDocRecord("D1", "10", "2026-10-05", 300_000.0, "IN", "7707083893"),
            PrimaryDocRecord("D2", "20", "2026-10-12", 90_000.0, "OUT", "6315000001"),  # расхождение суммы
            PrimaryDocRecord("D3", "99", "2026-10-25", 25_000.0, "OUT", "6317000002"),  # не оплачен в выписке
        ]
        manual = [
            ManualCashEntry("m1", "2026-10-22", 15_000.0, "OUT", "other", "Хозрасходы наличными", has_kkt_receipt=False)
        ]

        res = self.acc.reconcile(self.ops, docs, manual_cash_entries=manual, ens_balance_verified=False)
        self.assertEqual(res.matched_count, 1)
        types = {d.discrepancy_type for d in res.discrepancies}
        self.assertEqual(types, {"amount_mismatch", "missing_primary_doc", "unpaid_primary_doc"})
        self.assertGreaterEqual(len(res.what_requires_client_decision), 3)
        self.assertGreaterEqual(len(res.unchecked_items), 3)

    def test_tax_regimes_calculation_and_usn_minimum_tax(self) -> None:
        # УСН 6% от 300 000 = 18 000 ₽
        draft_6 = self.acc.build_tax_calendar_and_draft(
            draft_id="dr-usn6",
            company_id="comp_1",
            legal_form="IP",
            tax_regime="USN_INCOME_6",
            period="2026-10",
            operations=self.ops,
            self_employed_payouts_rub=60_000.0,
            ens_balance_rub=-5_000.0,
        )
        self.assertEqual(draft_6.calculated_tax_rub, 18_000.0)
        self.assertFalse(draft_6.minimum_tax_applied)
        self.assertEqual(len(draft_6. risk_warnings), 2)
        self.assertGreaterEqual(len(draft_6.unchecked_items), 2)

        # УСН 15% при высоких расходах переключается на минимальный налог 1% от доходов
        high_expense_ops = [
            StatementOperation("1", "2026-10-01", 1_000_000.0, "IN", "Выручка", 5),
            StatementOperation("2", "2026-10-15", 980_000.0, "OUT", "Закупка товара", 9),
        ]
        draft_15 = self.acc.build_tax_calendar_and_draft(
            draft_id="dr-usn15",
            company_id="comp_1",
            legal_form="OOO",
            tax_regime="USN_NET_15",
            period="2026-10",
            operations=high_expense_ops,
        )
        # 15% от 20 000 = 3 000 ₽ < 1% от 1 000 000 = 10 000 ₽ -> минимальный налог 10 000 ₽
        self.assertTrue(draft_15.minimum_tax_applied)
        self.assertEqual(draft_15.calculated_tax_rub, 10_000.0)

    def test_draft_consent_gate_blocks_export_until_explicit_consent(self) -> None:
        draft = self.acc.build_tax_calendar_and_draft(
            draft_id="dr-lock-1",
            company_id="comp_1",
            legal_form="IP",
            tax_regime="USN_INCOME_6",
            period="2026-10",
            operations=self.ops,
        )
        with self.assertRaises(DraftConsentRequiredError):
            self.gate.export_draft(draft.draft_id, client_id="founder_1")

        with self.assertRaises(DraftConsentRequiredError):
            self.gate.record_client_consent(draft.draft_id, "founder_1", "Ок")

        consent = self.gate.record_client_consent(
            draft.draft_id,
            "founder_1",
            "Это черновик, я проверю и подпишу сам",
        )
        self.assertEqual(consent["draft_id"], "dr-lock-1")

        exported = self.gate.export_draft(draft.draft_id, client_id="founder_1")
        self.assertEqual(exported["status"], "EXPORTED_AS_DRAFT_FOR_HUMAN_SIGNATURE")

        with self.assertRaises(AccountingComplianceError):
            AccountingAssistantDepartment.assert_no_accounting_service_claim(
                "Мы оказываем бухгалтерские услуги под ключ"
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
