# Факты, полученные капитаном (воспроизводимо, вне агентов)

## Артефакты и целостность
- Архивы: ~/Загрузки/BAIAS_v1.0_DeepSeek_Edition.zip (355524 B), ~/Загрузки/BAIAS_v1.0_OpenRouter_Edition.zip (355562 B). ~/Загрузки не изменялись.
- `unzip -t`: OK для обоих.
- sha256 DeepSeek: 44af61a56326278e83bebb3d64349b7602259040ff9b0fe81bb5bcb4475add6c
- sha256 OpenRouter: 638b0ff06b1b412242eb187794d524cd26735a279cd2951da590ee4c5dfe390e
- Распаковка: audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition, audit/or-openrouter/BAIAS_v1.0_OpenRouter_Edition

## Сравнение сборок
- Одинаковый список файлов (filelist-diff.txt пуст).
- Побайтно отличается ТОЛЬКО src/ai_dev_company/config.py (+ .env/.env.example исключены из сравнения содержимого).
- Отличие: openrouter_base_url "https://api.deepseek.com/v1" vs "https://openrouter.ai/api/v1"; router_provider "deepseek" vs "openrouter".
- Вывод: «DeepSeek Edition» — это один и тот же код с переключением базового URL провайдера.

## Секреты
- .env:6 DEEPSEEK_API_KEY=<len 34> mask sk-...ДА — КЛЮЧ ПОХОЖ НА НАСТОЯЩИЙ И ЛЕЖИТ В АРХИВЕ В ОТКРЫТОМ ВИДЕ.
- .env.example:6 DEEPSEEK_API_KEY=<len 34> — то же значение в примeре-шаблоне.

## Сборка
- python3 3.13.x в системе; pyproject requires-python >=3.11, dependencies = [] (пусто!), optional: dev=[pytest], gui=[fastapi, uvicorn, python-multipart, pypdf], all=...
- `python3 -m compileall src scripts` → exit 0.
- Установка тестов с нуля требует доустановки: pytest, fastapi, uvicorn, python-multipart, pypdf, а также НЕ задекларированных reportlab и httpx2 (test_gui.py, starlette testclient) — в pyproject их нет.

## Тесты (реальный прогон)
- venv создан в audit/.venv (не в /tmp: /tmp между вызовами не сохраняется под sandbox).
- python3 -m unittest discover -s tests: 62 теста, 12 ошибок импорта (pytest отсутствовал).
- PYTHONPATH=src, DEEPSEEK_API_KEY unset, офлайн: `pytest -q` → **188 passed, 14 subtests passed**, 15.95 s, exit 0.

## CLI
- `python3 -m ai_dev_company.cli --help` → exit 0, обширный набор команд (executor, parallel-review, models, leads-*, drafts, draft-approve, budget, audit, recover...).
- `scripts/smoke_cli.py --help` фактически ЗАПУСКАЕТ смоук: RESULT=PASS, PROJECT_ID=b2b-finder, TASKS=7, LEADS=2, QUALIFIED=2, APPROVED_DRAFTS=1, внешних вызовов нет.
