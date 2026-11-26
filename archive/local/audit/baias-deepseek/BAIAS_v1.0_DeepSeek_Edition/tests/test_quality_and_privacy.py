"""Unit tests for quality_and_privacy.py (BAIAS ТЗ v1.3, Stage 1–3)."""

import unittest

from ai_dev_company.quality_and_privacy import (
    BalanceMismatchError,
    BankOperation,
    BankStatementParser,
    CodeSecurityReport,
    DepartmentArtifact,
    DisputeCard,
    ITProjectPassport,
    MetricClaim,
    PIIScrubber,
    PrimaryDocument,
    QualityController,
    RefusedUnverifiableTask,
)


class TestPIIScrubber(unittest.TestCase):
    """Тестирование модуля обезличивания ПДн по 152-ФЗ."""

    def setUp(self) -> None:
        self.scrubber = PIIScrubber()

    def test_scrub_and_restore_all_pii_types(self) -> None:
        raw_text = (
            "Договор с ООО «Альфа» (ИНН 7707083893) и ИП Иванов Иван Иванович (ИНН 500100732259). "
            "Р/с компании 40702810500000012345, р/с ИП 40802810900000054321, "
            "карта физлица 40817810400000099999, корр. счёт 30101810400000000225. "
            "Контакты: Петров П.С., тел. +7 (999) 123-45-67, резервный 8-495-765-43-21, "
            "почта director@alfa-corp.ru и support@ip-ivanov.org."
        )

        scrubbed, mapping = self.scrubber.scrub(raw_text)

        self.assertNotIn("7707083893", scrubbed)
        self.assertNotIn("500100732259", scrubbed)
        self.assertNotIn("40702810500000012345", scrubbed)
        self.assertNotIn("40802810900000054321", scrubbed)
        self.assertNotIn("40817810400000099999", scrubbed)
        self.assertNotIn("30101810400000000225", scrubbed)
        self.assertNotIn("+7 (999) 123-45-67", scrubbed)
        self.assertNotIn("8-495-765-43-21", scrubbed)
        self.assertNotIn("director@alfa-corp.ru", scrubbed)
        self.assertNotIn("support@ip-ivanov.org", scrubbed)
        self.assertNotIn("Иванов Иван Иванович", scrubbed)
        self.assertNotIn("Петров П.С.", scrubbed)

        self.assertIn("<INN_1>", scrubbed)
        self.assertIn("<INN_2>", scrubbed)
        self.assertIn("<ACCOUNT_1>", scrubbed)
        self.assertIn("<ACCOUNT_2>", scrubbed)
        self.assertIn("<ACCOUNT_3>", scrubbed)
        self.assertIn("<ACCOUNT_4>", scrubbed)
        self.assertIn("<PHONE_1>", scrubbed)
        self.assertIn("<PHONE_2>", scrubbed)
        self.assertIn("<EMAIL_1>", scrubbed)
        self.assertIn("<EMAIL_2>", scrubbed)
        self.assertIn("<PERSON_1>", scrubbed)
        self.assertIn("<PERSON_2>", scrubbed)

        restored = self.scrubber.restore(scrubbed, mapping)
        self.assertEqual(restored, raw_text)

    def test_duplicate_pii_reuses_same_placeholder(self) -> None:
        raw_text = "Контакт Сидоров А.В. (ИНН 7707083893) подтвердил, что Сидоров А.В. владеет ИНН 7707083893."
        scrubbed, mapping = self.scrubber.scrub(raw_text)

        self.assertEqual(scrubbed.count("<PERSON_1>"), 2)
        self.assertEqual(scrubbed.count("<INN_1>"), 2)
        self.assertNotIn("<PERSON_2>", mapping)
        self.assertNotIn("<INN_2>", mapping)
        self.assertEqual(self.scrubber.restore(scrubbed, mapping), raw_text)

    def test_inn_checksum_validation(self) -> None:
        self.assertTrue(PIIScrubber.is_valid_inn_checksum("7707083893"))
        self.assertTrue(PIIScrubber.is_valid_inn_checksum("500100732259"))
        self.assertFalse(PIIScrubber.is_valid_inn_checksum("7707083890"))


class TestQualityController(unittest.TestCase):
    """Тестирование контролёра качества (CORE-05, Q-01..03, FIN-04, DEV-05, LOR-02)."""

    def setUp(self) -> None:
        self.qc = QualityController(max_returns_before_escalation=3)

    def test_serious_result_passes_all_4_criteria(self) -> None:
        report_text = "Выручка за Q1 составила 1500000 руб., чистая прибыль 350000 руб."
        metrics = [
            MetricClaim(name="Выручка Q1", value=1500000.0, source_id="bank_stmt_2026_q1", source_line=14),
            MetricClaim(name="Чистая прибыль Q1", value=350000.0, source_id="pnl_profile_q1", source_line=8),
        ]
        valid_sources = {"bank_stmt_2026_q1": "1C statement", "pnl_profile_q1": "Profile P&L"}
        artifacts = [
            DepartmentArtifact(
                department="Финансы",
                company_id="comp_1",
                metrics={"planned_fot": 500000.0, "available_fot_limit": 600000.0},
            ),
            DepartmentArtifact(
                department="Развитие",
                company_id="comp_1",
                metrics={"planned_fot": 500000.0},
            ),
        ]

        result = self.qc.evaluate_serious_result(
            report_text=report_text,
            metrics=metrics,
            department_artifacts=artifacts,
            valid_sources=valid_sources,
            verification_action=lambda: True,
            department="Финансы",
        )

        self.assertTrue(result.passed)
        self.assertTrue(result.metrics_grounded)
        self.assertTrue(result.no_internal_contradictions)
        self.assertTrue(result.third_party_ready)
        self.assertTrue(result.click_verifiable)
        self.assertEqual(len(result.disputes), 0)
        self.assertEqual(len(result.prohibition_violations), 0)

    def test_serious_result_fails_on_ungrounded_metrics_and_placeholders(self) -> None:
        report_text = "Маржинальность составила 24%. TODO: уточнить расходы на логистику [insert data]."
        metrics = [
            MetricClaim(name="Маржинальность", value=24.0, source_id=None),
        ]

        result = self.qc.evaluate_serious_result(
            report_text=report_text,
            metrics=metrics,
            verification_action="",
        )

        self.assertFalse(result.passed)
        self.assertFalse(result.metrics_grounded)
        self.assertFalse(result.third_party_ready)
        self.assertFalse(result.click_verifiable)
        self.assertGreaterEqual(len(result.placeholder_violations), 2)

    def test_prohibited_directives_scanner(self) -> None:
        fin_text = "Для покрытия кассового разрыва рекомендую взять кредит под 22% годовых и гарантируем окупаемость за 4 месяца."
        acc_text = "Наш модуль — это полноценная бухгалтерская услуга для вашего бизнеса."

        fin_violations = self.qc.scan_prohibited_directives(fin_text, department="Финансы")
        acc_violations = self.qc.scan_prohibited_directives(acc_text, department="Бухгалтерия")

        fin_codes = {v.rule_code for v in fin_violations}
        self.assertIn("FIN-04", fin_codes)
        self.assertIn("DEV-05", fin_codes)

        acc_codes = {v.rule_code for v in acc_violations}
        self.assertIn("LOR-02", acc_codes)

    def test_inter_department_contradiction_creates_dispute_card(self) -> None:
        fin_artifact = DepartmentArtifact(
            department="Финансы",
            company_id="llc_baia",
            metrics={"available_fot_limit": 1_200_000.0, "fot_monthly": 1_200_000.0},
            positions={"available_fot_limit": "Лимит ФОТ ограничен 1.2 млн руб. из-за резерва под НДС."},
            consequences={"available_fot_limit": "Соблюдение платёжного календаря без кассового разрыва."},
        )
        dev_artifact = DepartmentArtifact(
            department="Развитие",
            company_id="llc_baia",
            metrics={"planned_fot": 1_650_000.0, "fot_monthly": 1_650_000.0},
            positions={"planned_fot": "Для запуска новой линии продаж требуется ФОТ 1.65 млн руб."},
            consequences={"planned_fot": "Рост выручки на 25% в Q3, но риск дефицита оборотных средств."},
        )

        disputes = self.qc.detect_contradictions([fin_artifact, dev_artifact])
        self.assertGreaterEqual(len(disputes), 1)

        card: DisputeCard = disputes[0]
        self.assertEqual(card.company_id, "llc_baia")
        self.assertTrue(card.requires_human_decision)
        self.assertTrue(card.position_a)
        self.assertTrue(card.position_b)
        self.assertTrue(card.consequences_a)
        self.assertTrue(card.consequences_b)

    def test_double_acceptance_and_escalation_after_3_returns(self) -> None:
        task_id = "task_fin_model_01"
        self.qc.register_task(task_id, internal_qc_passed=True)

        s1 = self.qc.register_client_return(task_id, "Не учтены комиссии эквайринга за март")
        self.assertEqual(s1.return_count, 1)
        self.assertEqual(s1.status, "needs_revision")

        s2 = self.qc.register_client_return(task_id, "Разбивка по статьям ДДС не совпадает с управленкой")
        self.assertEqual(s2.return_count, 2)
        self.assertEqual(s2.status, "needs_revision")

        s3 = self.qc.register_client_return(task_id, "Снова неверная ставка УСН в расчёте")
        self.assertEqual(s3.return_count, 3)
        self.assertEqual(s3.status, "escalated_to_founder")
        self.assertEqual(len(s3.return_history), 3)


class TestITProjectPassport(unittest.TestCase):
    """Тестирование валидатора паспорта IT-проекта (IT-04, IT-05) и сканера безопасности."""

    def test_valid_passport_passes(self) -> None:
        passport = ITProjectPassport(
            deliverable_description="REST API сервис синхронизации остатков со складом",
            verification_command_or_steps="pytest tests/test_sync_api.py -v",
            acceptance_criteria=["Время ответа < 200 мс", "Покрытие тестами >= 85%"],
            deadline_days=10,
            estimated_cost_usd=1200.0,
            is_verifiable=True,
        )
        self.assertTrue(passport.validate_before_start())

    def test_unverifiable_or_incomplete_passport_raises_refused(self) -> None:
        bad_passport = ITProjectPassport(
            deliverable_description="Сделать красивый ИИ-модуль",
            verification_command_or_steps="",
            acceptance_criteria=[],
            deadline_days=5,
            estimated_cost_usd=500.0,
            is_verifiable=False,
        )
        with self.assertRaises(RefusedUnverifiableTask) as ctx:
            bad_passport.validate_before_start()

        err = ctx.exception
        self.assertIn("is_verifiable=False", err.missing_or_invalid_fields)
        self.assertIn("verification_command_or_steps", err.missing_or_invalid_fields)
        self.assertIn("acceptance_criteria", err.missing_or_invalid_fields)

    def test_static_security_scanner_detects_secrets_dangerous_calls_and_missing_auth(self) -> None:
        vulnerable_code = '''
import os
import subprocess
from fastapi import FastAPI

app = FastAPI()
OPENAI_KEY = "sk-proj1234567890abcdefghijklmnop"
password = "super_secret_password_123"

@app.post("/api/v1/payouts")
def create_payout(payload: dict):
    cmd = payload.get("cmd", "echo ok")
    eval(cmd)
    subprocess.run(cmd, shell=True)
    return {"status": "ok"}
'''
        report: CodeSecurityReport = ITProjectPassport.scan_code_security(vulnerable_code)
        self.assertFalse(report.passed)

        categories = {f.category for f in report.findings}
        self.assertIn("leaked_secret", categories)
        self.assertIn("dangerous_call", categories)
        self.assertIn("missing_auth", categories)

    def test_static_security_scanner_passes_clean_authenticated_code(self) -> None:
        clean_code = '''
import os
from fastapi import FastAPI, Depends

app = FastAPI()
API_TOKEN_ENV = os.getenv("BAIAS_API_TOKEN")

@app.get("/api/v1/reports")
def get_reports(user=Depends(verify_token)):
    return {"reports": []}
'''
        report = ITProjectPassport.scan_code_security(clean_code)
        self.assertTrue(report.passed)
        self.assertEqual(len(report.findings), 0)


class TestBankStatementParser(unittest.TestCase):
    """Тестирование парсера 1CClientBankExchange, CSV и сверки первичных документов (DATA-01, FIN-01, ACC-01)."""

    def setUp(self) -> None:
        self.parser = BankStatementParser()

    def test_parse_1c_statement_and_reconcile_primary_docs(self) -> None:
        sample_1c = """1CClientBankExchange
ВерсияФормата=1.03
Кодировка=Windows
СекцияРасчСчет
ДатаНачала=01.03.2026
ДатаКонца=31.03.2026
РасчСчет=40702810500000012345
НачальныйОстаток=100000.00
ВсегоПоступило=250000.00
ВсегоСписано=90000.00
КонечныйОстаток=260000.00
КонецРасчСчет
СекцияДокумент=Платежное поручение
Номер=101
Дата=05.03.2026
Сумма=250000.00
ПлательщикСчет=40702810111111111111
ПлательщикИНН=7707083893
ПолучательСчет=40702810500000012345
ПолучательИНН=7701234567
ДатаПоступило=05.03.2026
НазначениеПлатежа=Оплата по договору №45 за разработку ПО
КонецДокумента
СекцияДокумент=Платежное поручение
Номер=202
Дата=12.03.2026
Сумма=60000.00
ПлательщикСчет=40702810500000012345
ПлательщикИНН=7701234567
ПолучательСчет=40802810222222222222
ПолучательИНН=500100732259
ДатаСписано=12.03.2026
НазначениеПлатежа=Оплата по счету №12 за аренду сервера
КонецДокумента
СекцияДокумент=Платежное поручение
Номер=203
Дата=18.03.2026
Сумма=30000.00
ПлательщикСчет=40702810500000012345
ПлательщикИНН=7701234567
ПолучательСчет=40702810333333333333
ПолучательИНН=7736207543
ДатаСписано=18.03.2026
НазначениеПлатежа=Оплата услуг связи без закрывающего акта
КонецДокумента
КонецФайла
"""
        stmt = self.parser.parse_1c(sample_1c, strict_balance=True)
        self.assertTrue(stmt.is_balanced)
        self.assertEqual(stmt.opening_balance, 100000.00)
        self.assertEqual(stmt.total_income, 250000.00)
        self.assertEqual(stmt.total_expense, 90000.00)
        self.assertEqual(stmt.closing_balance, 260000.00)
        self.assertEqual(len(stmt.operations), 3)

        self.assertEqual(stmt.operations[0].source_line, 13)
        self.assertEqual(stmt.operations[0].direction, "IN")
        self.assertEqual(stmt.operations[1].source_line, 24)
        self.assertEqual(stmt.operations[1].direction, "OUT")
        self.assertEqual(stmt.operations[2].source_line, 35)

        primary_docs = [
            PrimaryDocument(
                doc_id="ACT-101",
                doc_number="101",
                date="05.03.2026",
                amount=250000.00,
                direction="IN",
                counterparty_inn="7707083893",
            ),
            PrimaryDocument(
                doc_id="UPD-202",
                doc_number="202",
                date="12.03.2026",
                amount=55000.00,
                direction="OUT",
                counterparty_inn="500100732259",
            ),
            PrimaryDocument(
                doc_id="INV-999",
                doc_number="999",
                date="25.03.2026",
                amount=15000.00,
                direction="OUT",
                counterparty_inn="7700000000",
            ),
        ]

        recon = self.parser.reconcile_with_primary_docs(stmt, primary_docs)
        self.assertEqual(recon.matched_count, 1)
        self.assertFalse(recon.is_clean)

        disc_types = {d.discrepancy_type for d in recon.discrepancies}
        self.assertIn("amount_mismatch", disc_types)
        self.assertIn("missing_primary_doc", disc_types)
        self.assertIn("unpaid_primary_doc", disc_types)

    def test_parse_csv_statement_and_detect_broken_balance(self) -> None:
        csv_data = (
            "doc_number,date,amount,direction,payer_account,recipient_account,counterparty_inn,purpose\n"
            "10,2026-03-01,50000.00,IN,40702810111111111111,40702810500000012345,7707083893,Аванс от покупателя\n"
            "11,2026-03-02,12500.50,OUT,40702810500000012345,40802810222222222222,500100732259,Оплата хостинга\n"
        )
        res_ok = self.parser.parse_csv(
            csv_data,
            opening_balance=10000.00,
            closing_balance=47499.50,
            account_number="40702810500000012345",
            strict_balance=True,
        )
        self.assertTrue(res_ok.is_balanced)
        self.assertEqual(res_ok.operations[0].source_line, 2)
        self.assertEqual(res_ok.operations[1].source_line, 3)

        with self.assertRaises(BalanceMismatchError):
            self.parser.parse_csv(
                csv_data,
                opening_balance=10000.00,
                closing_balance=99999.00,
                strict_balance=True,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
