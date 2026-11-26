"""Unit- и интеграционные тесты для `company_ceo_and_api.py` (BAIAS ТЗ v1.3)."""

from __future__ import annotations

import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_dev_company.company_ceo_and_api import (
    BAIAS_MODES,
    ClientKeyVault,
    CompanyCEO,
    CompanyInstanceManager,
    CompanyTaskQueue,
    CryptoIntegrityError,
    MonthlyAssistantCycle,
    PathTraversalError,
    create_baias_router,
)


class TestCompanyInstanceIsolation(unittest.TestCase):
    """Тесты изоляции инстансов компаний (`DEL-01`) и сохранения данных при смене режима (`APP-03`)."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.manager = CompanyInstanceManager(self.root)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_creates_isolated_sqlite_and_workspace_directories(self) -> None:
        info_a = self.manager.create_company(
            "alpha_corp", name="Alpha Corp", mode="A", initial_facts={"inn": "7701234567"}
        )
        info_b = self.manager.create_company(
            "beta_llc", name="Beta LLC", mode="B", initial_facts={"inn": "7809876543"}
        )

        db_a = self.root / "instances" / "alpha_corp" / "company.sqlite3"
        ws_a = self.root / "instances" / "alpha_corp" / "workspace"
        db_b = self.root / "instances" / "beta_llc" / "company.sqlite3"
        ws_b = self.root / "instances" / "beta_llc" / "workspace"

        self.assertTrue(db_a.is_file())
        self.assertTrue(ws_a.is_dir())
        self.assertTrue(db_b.is_file())
        self.assertTrue(ws_b.is_dir())
        self.assertNotEqual(info_a["db_path"], info_b["db_path"])
        self.assertNotEqual(info_a["workspace_dir"], info_b["workspace_dir"])

    def test_strict_data_isolation_between_company_a_and_company_b(self) -> None:
        self.manager.create_company("company_a", mode="A")
        self.manager.create_company("company_b", mode="D")

        vault = ClientKeyVault(self.manager, platform_secret="test-master-secret")
        queue = CompanyTaskQueue(self.manager, key_vault=vault)

        self.manager.upsert_facts("company_a", {"secret_revenue": 950_000, "bank": "Alfa"})
        self.manager.save_artifact(
            "company_a",
            "fin_plan.json",
            {"budget": 500_000},
            artifact_type="financial_plan",
            is_demo=False,
        )
        vault.store_key("company_a", "openrouter", "sk-or-v1-secretkeycompanyA9f2a")
        queue.enqueue_task(
            "company_a",
            title="Аудит ДДС",
            verbatim_text="Провести построчную сверку выписки за октябрь exact text!",
            target_departments=["finance", "accounting"],
            created_by="founder_a",
        )

        self.assertEqual(self.manager.get_facts("company_b"), {})
        self.assertEqual(self.manager.list_artifacts("company_b"), [])
        self.assertIsNone(vault.get_masked_key("company_b"))
        self.assertEqual(vault.list_masked_keys("company_b"), [])
        self.assertEqual(queue.list_tasks("company_b"), [])

        self.assertEqual(self.manager.get_facts("company_a")["secret_revenue"], 950_000)
        self.assertEqual(len(self.manager.list_artifacts("company_a")), 1)
        self.assertEqual(vault.get_masked_key("company_a"), "sk-or-...9f2a")
        self.assertEqual(len(queue.list_tasks("company_a")), 1)

    def test_path_traversal_protection_on_company_id_and_artifacts(self) -> None:
        malicious_ids = [
            "../evil",
            "../../etc/passwd",
            "alpha/../beta",
            "alpha/beta",
            "alpha\\beta",
            ".hidden_company",
            "company\x00null",
            "a",
            "",
        ]
        for bad_id in malicious_ids:
            with self.subTest(bad_id=bad_id):
                with self.assertRaises(PathTraversalError):
                    self.manager.create_company(bad_id)

        self.manager.create_company("safe_co")
        malicious_filenames = [
            "../company.sqlite3",
            "../../outside.txt",
            "sub/nested.txt",
            "\\windows\\path.txt",
            ".env",
        ]
        for bad_file in malicious_filenames:
            with self.subTest(bad_file=bad_file):
                with self.assertRaises(PathTraversalError):
                    self.manager.save_artifact("safe_co", bad_file, "data")

    def test_mode_switch_preserves_all_company_data_app03(self) -> None:
        self.manager.create_company(
            "switch_co",
            mode="A",
            initial_facts={"stage": "seed", "runway_months": 14},
        )
        vault = ClientKeyVault(self.manager)
        queue = CompanyTaskQueue(self.manager, vault)

        vault.store_key("switch_co", "openai", "sk-proj-1234567890abcdef4455")
        self.manager.save_artifact("switch_co", "roadmap.md", "# Product Roadmap")
        task = queue.enqueue_task(
            "switch_co",
            title="Настроить CI/CD",
            verbatim_text="Поднять пайплайн деплоя на staging и prod",
            target_departments=["it", "development"],
        )

        switched = self.manager.switch_mode("switch_co", "D", reason="transition_to_ops")
        self.assertEqual(switched["current_mode"], "D")
        self.assertEqual(len(switched["mode_history"]), 1)
        self.assertEqual(switched["mode_history"][0]["old_mode"], "A")
        self.assertEqual(switched["mode_history"][0]["new_mode"], "D")

        self.assertEqual(self.manager.get_facts("switch_co")["runway_months"], 14)
        self.assertEqual(len(self.manager.list_artifacts("switch_co")), 1)
        self.assertEqual(vault.get_masked_key("switch_co"), "sk-pro...4455")
        tasks_after = queue.list_tasks("switch_co")
        self.assertEqual(len(tasks_after), 1)
        self.assertEqual(tasks_after[0]["task_id"], task["task_id"])


class TestClientKeyVaultAndDemoFallback(unittest.TestCase):
    """Тесты шифрования ключей, маскирования, очистки логов (`DEL-02`) и DEMO-режима (`DEL-03`)."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.manager = CompanyInstanceManager(self.root)
        self.vault = ClientKeyVault(
            self.manager, platform_secret="unit-test-platform-secret-key-2026"
        )
        self.manager.create_company("vault_co", demo_quota_limit=2)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_encryption_stores_only_ciphertext_and_verifies_hmac_del02(self) -> None:
        raw_secret = "sk-or-v1-8899aabbccddeeff0011223344559f2a"
        res = self.vault.store_key("vault_co", "openrouter", raw_secret)

        self.assertEqual(res["masked_key"], "sk-or-...9f2a")
        self.assertEqual(self.vault.get_masked_key("vault_co"), "sk-or-...9f2a")

        db_path = self.manager.get_db_path("vault_co")
        raw_db_bytes = db_path.read_bytes()
        self.assertNotIn(raw_secret.encode("utf-8"), raw_db_bytes)

        with sqlite3.connect(str(db_path)) as conn:
            row = conn.execute(
                "SELECT ciphertext_hex, auth_tag_hex FROM api_keys WHERE provider = 'openrouter'"
            ).fetchone()
            self.assertIsNotNone(row)
            self.assertNotIn(raw_secret, row[0])

        decrypted = self.vault.decrypt_key_for_gateway("vault_co", "openrouter")
        self.assertEqual(decrypted, raw_secret)

        with sqlite3.connect(str(db_path)) as conn:
            tampered = "ff" + row[0][2:] if not row[0].startswith("ff") else "00" + row[0][2:]
            conn.execute(
                "UPDATE api_keys SET ciphertext_hex = ? WHERE provider = 'openrouter'",
                (tampered,),
            )
            conn.commit()

        with self.assertRaises(CryptoIntegrityError):
            self.vault.decrypt_key_for_gateway("vault_co", "openrouter")

    def test_sanitize_log_scrubs_known_and_pattern_keys_del02(self) -> None:
        raw_key = "sk-or-v1-supersecretclientkey1234569f2a"
        self.vault.store_key("vault_co", "openrouter", raw_key)
        other_pattern_key = "sk-proj-abcdef0123456789xyz7788"

        dirty_log = (
            f"ERROR calling upstream with Authorization: Bearer {raw_key} "
            f"and fallback key={other_pattern_key} for company=vault_co"
        )
        clean_log = self.vault.sanitize_log(dirty_log, company_id="vault_co")

        self.assertNotIn(raw_key, clean_log)
        self.assertNotIn(other_pattern_key, clean_log)
        self.assertIn("sk-or-...9f2a", clean_log)
        self.assertIn("sk-pro...7788", clean_log)

    def test_demo_fallback_and_forced_is_demo_flag_del03(self) -> None:
        ctx_demo = self.vault.resolve_execution_context(
            "vault_co", consume_demo_quota=True
        )
        self.assertEqual(ctx_demo.mode, "DEMO")
        self.assertTrue(ctx_demo.is_demo)
        self.assertEqual(ctx_demo.quota_limit, 2)
        self.assertEqual(ctx_demo.quota_used, 1)
        self.assertEqual(ctx_demo.quota_remaining, 1)

        ctx_demo_2 = self.vault.resolve_execution_context(
            "vault_co", consume_demo_quota=True
        )
        self.assertEqual(ctx_demo_2.quota_used, 2)
        self.assertEqual(ctx_demo_2.quota_remaining, 0)

        with self.assertRaises(PermissionError):
            self.vault.resolve_execution_context("vault_co", consume_demo_quota=True)

        self.vault.store_key("vault_co", "openrouter", "sk-or-v1-validproductionkey1122")
        ctx_prod = self.vault.resolve_execution_context(
            "vault_co", consume_demo_quota=True
        )
        self.assertEqual(ctx_prod.mode, "CLIENT_KEY")
        self.assertFalse(ctx_prod.is_demo)
        self.assertEqual(ctx_prod.masked_key, "sk-or-...1122")


class TestTaskQueueCEOAndMonthlyAssistantCycle(unittest.TestCase):
    """Тесты очереди задач (`QUE-01`), совместных задач (`CORE-04`), сверки (`CORE-05`) и Этапа 6."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.manager = CompanyInstanceManager(self.root)
        self.vault = ClientKeyVault(self.manager)
        self.queue = CompanyTaskQueue(self.manager, self.vault)
        self.ceo = CompanyCEO(self.manager, self.vault, self.queue)
        self.cycle = MonthlyAssistantCycle(
            self.manager, self.vault, self.queue, self.ceo
        )
        self.manager.create_company(
            "acme_tech",
            name="Acme Tech",
            mode="D",
            connected_departments=["finance", "accounting", "development", "it"],
        )

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_single_and_joint_department_tasks_que01_core04(self) -> None:
        verbatim_single = "Подготовить платёжный календарь на ноябрь 2026 без округлений!"
        t_single = self.queue.enqueue_task(
            "acme_tech",
            title="Платёжный календарь",
            verbatim_text=verbatim_single,
            target_departments=["finance"],
            created_by="client",
        )
        self.assertEqual(t_single["task_scope"], "single")
        self.assertEqual(t_single["lead_department"], "finance")
        self.assertEqual(t_single["participant_departments"], [])
        self.assertEqual(t_single["verbatim_text"], verbatim_single)
        self.assertTrue(t_single["is_demo"])

        verbatim_joint = (
            "Согласовать миграцию БД в кластер Kubernetes: оценить бюджет, SLA и даунтайм."
        )
        t_joint = self.queue.enqueue_task(
            "acme_tech",
            title="Миграция кластера БД",
            verbatim_text=verbatim_joint,
            target_departments=["development", "it", "finance"],
            created_by="founder",
        )
        self.assertEqual(t_joint["task_scope"], "joint")
        self.assertEqual(t_joint["lead_department"], "development")
        self.assertEqual(t_joint["participant_departments"], ["it", "finance"])
        self.assertEqual(t_joint["verbatim_text"], verbatim_joint)

        coordinated = self.ceo.coordinate_task("acme_tech", t_joint["task_id"])
        self.assertEqual(coordinated["task"]["status"], "COMPLETED")
        self.assertIn("development", coordinated["contributions"])
        self.assertIn("it", coordinated["contributions"])
        self.assertIn("finance", coordinated["contributions"])
        self.assertTrue(coordinated["artifact"]["is_demo"])

    def test_monthly_assistant_cycle_generates_dispute_card_and_summary_stage6(self) -> None:
        summary = self.cycle.run_cycle(
            company_id="acme_tech",
            period="2026-10",
            monthly_input={
                "statement": {
                    "revenue": 150_000.0,
                    "cash_balance": 95_000.0,
                    "available_limit": 60_000.0,
                },
                "facts": {
                    "headcount": 18,
                    "tax_regime": "USN_6",
                },
                "departments": {
                    "finance": {
                        "available_limit": 60_000.0,
                        "development_limit": 35_000.0,
                        "it_limit": 12_000.0,
                        "tax_reserve": 7_000.0,
                        "planned_expenses": 5_000.0,
                    },
                    "accounting": {
                        "planned_expenses": 4_000.0,
                        "tax_obligation": 9_000.0,
                    },
                    "development": {
                        "planned_expenses": 52_000.0,
                    },
                    "it": {
                        "planned_expenses": 15_500.0,
                    },
                },
            },
        )

        self.assertEqual(summary.company_id, "acme_tech")
        self.assertEqual(summary.period, "2026-10")
        self.assertTrue(summary.is_demo)

        self.assertEqual(summary.updated_profile_facts["headcount"], 18)
        self.assertEqual(
            summary.updated_profile_facts["period_2026-10_revenue"], 150_000.0
        )

        for dept in ("finance", "accounting", "development", "it"):
            self.assertIn(dept, summary.department_reports)
            self.assertTrue(summary.department_reports[dept]["is_demo"])
        self.assertEqual(len(summary.acceptance_acts), 4)

        self.assertGreaterEqual(len(summary.disputes), 3)
        dev_dispute = next(
            d
            for d in summary.disputes
            if d["metric_name"] == "development_planned_expenses_vs_finance_limit"
        )
        self.assertEqual(dev_dispute["expected_limit"], 35_000.0)
        self.assertEqual(dev_dispute["actual_requested"], 52_000.0)
        self.assertEqual(dev_dispute["delta"], 17_000.0)
        self.assertGreaterEqual(len(dev_dispute["options"]), 2)
        for opt in dev_dispute["options"]:
            self.assertTrue(opt["risk_consequence"])

        self.assertGreaterEqual(len(summary.decisions_requiring_signature), 7)
        saved_artifact = self.manager.read_artifact(
            "acme_tech", summary.artifact_filename
        )
        self.assertTrue(saved_artifact["is_demo"])
        parsed_content = json.loads(saved_artifact["content"])
        self.assertEqual(parsed_content["period"], "2026-10")


class TestFastAPIRouterEndpoints(unittest.TestCase):
    """Интеграционные тесты FastAPI-роутера `create_baias_router` через `TestClient`."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.app = FastAPI(title="ADC v0.5.0 + BAIAS v1.3 Test App")
        self.router = create_baias_router(
            self.root, platform_secret="router-test-secret"
        )
        self.app.include_router(self.router)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_get_modes_endpoint_app01(self) -> None:
        resp = self.client.get("/api/baias/modes")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["count"], 4)
        codes = [m["code"] for m in data["modes"]]
        self.assertEqual(codes, ["A", "B", "C", "D"])
        self.assertEqual(set(data["departments_catalog"]), set(BAIAS_MODES["D"]["default_departments"]))

    def test_full_api_lifecycle_isolation_keys_tasks_cycle_and_pricing(self) -> None:
        r1 = self.client.post(
            "/api/baias/companies",
            json={
                "company_id": "startup_one",
                "name": "Startup One",
                "mode": "A",
                "initial_facts": {"founder": "Alice", "initial_capital": 50000},
            },
        )
        self.assertEqual(r1.status_code, 201)
        body1 = r1.json()
        self.assertEqual(body1["company"]["company_id"], "startup_one")
        self.assertEqual(body1["execution_context"]["mode"], "DEMO")
        self.assertTrue(body1["execution_context"]["is_demo"])

        r2 = self.client.post(
            "/api/baias/companies",
            json={"company_id": "startup_two", "name": "Startup Two", "mode": "C"},
        )
        self.assertEqual(r2.status_code, 201)

        r_bad = self.client.post(
            "/api/baias/companies",
            json={"company_id": "../traversal_hack", "mode": "A"},
        )
        self.assertEqual(r_bad.status_code, 400)

        raw_api_key = "sk-or-v1-99887766554433221100aabbccdd9f2a"
        r_key = self.client.post(
            "/api/baias/companies/startup_one/keys",
            json={
                "provider": "openrouter",
                "raw_key": raw_api_key,
                "label": "prod-key",
            },
        )
        self.assertEqual(r_key.status_code, 201)
        key_payload = r_key.json()
        self.assertEqual(key_payload["key"]["masked_key"], "sk-or-...9f2a")
        self.assertNotIn(raw_api_key, json.dumps(key_payload))
        self.assertEqual(key_payload["execution_context"]["mode"], "CLIENT_KEY")
        self.assertFalse(key_payload["execution_context"]["is_demo"])

        r_get_keys_1 = self.client.get("/api/baias/companies/startup_one/keys")
        self.assertEqual(r_get_keys_1.status_code, 200)
        self.assertEqual(r_get_keys_1.json()["masked_key"], "sk-or-...9f2a")
        self.assertNotIn(raw_api_key, r_get_keys_1.text)

        r_get_keys_2 = self.client.get("/api/baias/companies/startup_two/keys")
        self.assertEqual(r_get_keys_2.status_code, 200)
        self.assertIsNone(r_get_keys_2.json()["masked_key"])
        self.assertTrue(r_get_keys_2.json()["execution_context"]["is_demo"])

        r_task = self.client.post(
            "/api/baias/companies/startup_one/tasks",
            json={
                "title": "Запуск биллинга и учёт выручки",
                "verbatim_text": "Интегрировать эквайринг и настроить проводки УСН в бухгалтерии",
                "target_departments": ["development", "finance", "accounting"],
                "created_by": "founder",
            },
        )
        self.assertEqual(r_task.status_code, 201)
        task_data = r_task.json()["task"]
        self.assertEqual(task_data["task_scope"], "joint")
        self.assertEqual(task_data["lead_department"], "development")
        self.assertEqual(task_data["participant_departments"], ["finance", "accounting"])
        self.assertFalse(task_data["is_demo"])

        r_list_tasks_1 = self.client.get("/api/baias/companies/startup_one/tasks")
        self.assertEqual(r_list_tasks_1.status_code, 200)
        self.assertEqual(r_list_tasks_1.json()["count"], 1)

        r_list_tasks_2 = self.client.get("/api/baias/companies/startup_two/tasks")
        self.assertEqual(r_list_tasks_2.status_code, 200)
        self.assertEqual(r_list_tasks_2.json()["count"], 0)

        r_mode = self.client.post(
            "/api/baias/companies/startup_one/mode",
            json={"mode": "D", "reason": "Переход к ежемесячному сопровождению"},
        )
        self.assertEqual(r_mode.status_code, 200)
        mode_body = r_mode.json()
        self.assertEqual(mode_body["company"]["current_mode"], "D")
        self.assertEqual(mode_body["facts"]["founder"], "Alice")
        self.assertEqual(len(mode_body["tasks"]), 1)
        self.assertEqual(len(mode_body["keys"]), 1)

        r_cycle = self.client.post(
            "/api/baias/companies/startup_one/assistant-cycle",
            json={
                "period": "2026-10",
                "statement": {
                    "revenue": 210_000.0,
                    "cash_balance": 140_000.0,
                    "available_limit": 80_000.0,
                },
                "facts": {"active_customers": 320},
                "departments": {
                    "finance": {
                        "available_limit": 80_000.0,
                        "development_limit": 40_000.0,
                        "planned_expenses": 8_000.0,
                    },
                    "accounting": {"planned_expenses": 6_000.0},
                    "development": {"planned_expenses": 58_000.0},
                    "it": {"planned_expenses": 14_000.0},
                },
            },
        )
        self.assertEqual(r_cycle.status_code, 200)
        cycle_body = r_cycle.json()
        self.assertEqual(cycle_body["period"], "2026-10")
        self.assertFalse(cycle_body["is_demo"])
        self.assertEqual(cycle_body["updated_profile_facts"]["active_customers"], 320)
        self.assertEqual(len(cycle_body["acceptance_acts"]), 4)
        self.assertGreaterEqual(len(cycle_body["disputes"]), 1)
        self.assertEqual(cycle_body["disputes"][0]["delta"], 18_000.0)
        self.assertGreaterEqual(len(cycle_body["decisions_requiring_signature"]), 5)

        r_quote = self.client.post(
            "/api/baias/pricing/quote",
            json={
                "mode": "D",
                "departments": ["finance", "accounting", "development", "it"],
                "billing_months": 12,
                "use_client_key": True,
                "promo_code": "BAIAS10",
            },
        )
        self.assertEqual(r_quote.status_code, 200)
        quote = r_quote.json()
        self.assertEqual(quote["mode"], "D")
        self.assertEqual(quote["discount_percent"], 40.0)
        self.assertLess(quote["final_total_usd"], quote["gross_total_usd"])
        self.assertGreaterEqual(len(quote["discounts_applied"]), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
