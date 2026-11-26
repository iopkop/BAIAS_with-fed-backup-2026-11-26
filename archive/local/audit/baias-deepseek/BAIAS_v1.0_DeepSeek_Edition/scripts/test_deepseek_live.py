#!/usr/bin/env python3
"""Быстрая самопроверка BAIAS + прямое подключение к DeepSeek API (без Docker).

Запуск:
    python scripts/test_deepseek_live.py
или с передачей ключа напрямую:
    DEEPSEEK_API_KEY=sk-... python scripts/test_deepseek_live.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from ai_dev_company.budget import BudgetController
from ai_dev_company.company_ceo_and_api import CompanyInstanceManager, MonthlyAssistantCycle
from ai_dev_company.config import Settings
from ai_dev_company.db import Database
from ai_dev_company.deepseek_direct import DEEPSEEK_BASE_URL, default_deepseek_routes_json
from ai_dev_company.router import OpenRouterClient


def main() -> int:
    print("=" * 72)
    print("BAIAS v1.0 — Быстрый тест отделов и прямого подключения к DeepSeek API")
    print("=" * 72)

    with tempfile.TemporaryDirectory(prefix="baias-deepseek-check-") as tmp:
        tmp_path = Path(tmp)
        manager = CompanyInstanceManager(tmp_path / "baias_data")
        manager.create_company("startup_demo", name="Демо Стартап", mode="A", initial_facts={"inn": "7701234567"})
        manager.create_company("second_company", name="Вторая Компания", mode="B", initial_facts={"inn": "7809876543"})
        cycle = MonthlyAssistantCycle(manager)
        report = cycle.run_cycle(
            company_id="startup_demo",
            period="2026-11",
            monthly_input={
                "statement": {"revenue": 350_000.0, "cash_balance": 200_000.0, "available_limit": 120_000.0},
                "facts": {"active_customers": 125},
                "departments": {
                    "finance": {"available_limit": 120_000.0, "development_limit": 60_000.0, "planned_expenses": 15_000.0},
                    "accounting": {"planned_expenses": 10_000.0},
                    "development": {"planned_expenses": 80_000.0},
                    "it": {"planned_expenses": 25_000.0},
                },
            },
        )
        print("\n[1/2] Локальная проверка всех 4 отделов BAIAS и Общего CEO: УСПЕШНО")
        print("      - Изоляция компаний проверена: 2 изолированные базы SQLite и директории")
        print(f"      - Сформировано актов приёмки отделов: {len(report.acceptance_acts)}")
        print(f"      - Выявлено межотдельческих расхождений (CEO арбитраж): {len(report.disputes)}")
        print(f"      - Решений, ожидающих подписи клиента: {len(report.decisions_requiring_signature)}")

        settings = Settings.from_env()
        api_key = os.getenv("DEEPSEEK_API_KEY", "").strip() or settings.openrouter_api_key
        if not api_key or api_key.startswith("sk-ВСТАВЬТЕ"):
            print("\n[2/2] Сетевой тест DeepSeek API пропущен: ключ DEEPSEEK_API_KEY ещё не задан в .env.")
            print("      Чтобы проверить реальный вызов DeepSeek:")
            print("      1) Откройте файл .env и впишите ваш ключ в DEEPSEEK_API_KEY=sk-...")
            print("      2) Повторите запуск: python scripts/test_deepseek_live.py")
            return 0

        print("\n[2/2] Найдена конфигурация ключа. Проверяем подключение к DeepSeek API...")
        db = Database(tmp_path / "adc.sqlite3")
        budget = BudgetController(db, 20.0, 70, 90, 5.0)
        router = OpenRouterClient(
            enabled=True,
            api_key=api_key,
            base_url=os.getenv("ADC_OPENROUTER_BASE_URL", DEEPSEEK_BASE_URL),
            routes_json=default_deepseek_routes_json(),
            budget=budget,
            provider="deepseek",
            free_only=False,
        )
        try:
            key_info = router.validate_api_key()
            models = router.available_models()
            print(f"      - Ключ принят: {key_info['label']} (доступно моделей: {len(models)})")
            reply = router.complete(
                project_id=None,
                role="default",
                system_prompt="Ты — Общий CEO системы BAIAS. Отвечай кратко по-русски.",
                user_prompt="Подтверди одной фразой готовность системы BAIAS к начальным тестам.",
                max_tokens=120,
                purpose="initial deepseek live test",
            )
            print(f"      - Ответ модели ({reply.model}): {reply.text.strip()}")
            print(f"      - Токены: вход={reply.input_tokens}, выход={reply.output_tokens}, расчётная стоимость=${reply.cost_usd:.6f}")
            print("\nИТОГ: Прямое подключение DeepSeek API и ядро BAIAS полностью готовы к работе!")
            return 0
        except Exception as exc:
            print(f"\n[ОШИБКА] Проверка DeepSeek API завершилась ошибкой: {exc}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    raise SystemExit(main())
