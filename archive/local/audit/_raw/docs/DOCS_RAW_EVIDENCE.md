# Raw evidence — документация, установка, CLI-манифест, live-пробы API

Дата: 2026-11-05. Сборка: `audit/startup-platform/baias-platform` (92 файла, sha256 zip 43a15ed0…1397b4).
Интерпретатор для проб: `/home/bazil/Документы/deepseek-harness/BAIAS/audit/.venv/bin/python` (Python 3.13.5), `PYTHONPATH=src`,
переменные `DEEPSEEK_API_KEY`/`OPENROUTER_API_KEY` сняты через `env -u`, данные в `mktemp -d`.

## 1. Побайтовая сверка документов со старой сборкой (`cmp`, old=audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition)

```
IDENTICAL  README.md
IDENTICAL  docs/ARCHITECTURE.md
IDENTICAL  docs/BACKUP_RESTORE_RU.md
IDENTICAL  docs/GUI_AUDIT_RU.md
IDENTICAL  docs/GUI_RU.md
IDENTICAL  docs/INSTALL_LINUX_RU.md
IDENTICAL  docs/SECURITY.md
IDENTICAL  docs/STATUS_REPORT_RU.md
IDENTICAL  original-materials/START_HERE_RU.md
IDENTICAL  pyproject.toml
IDENTICAL  docker-compose.yml
IDENTICAL  Dockerfile
```
Отличие состава файлов (.md/.env*):
```
< ./.env
< ./.env.example
< ./.pytest_cache/README.md
< ./ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md
```
→ ни один документ не изменён и не добавлен; удалены 3 документа/шаблона.

## 2. Упоминания продукта в документации

```
README.md                         baias=0 deepseek=0
docs/ARCHITECTURE.md              baias=0 deepseek=0
docs/BACKUP_RESTORE_RU.md         baias=0 deepseek=0
docs/GUI_AUDIT_RU.md              baias=0 deepseek=0
docs/GUI_RU.md                    baias=0 deepseek=0
docs/INSTALL_LINUX_RU.md          baias=0 deepseek=0
docs/SECURITY.md                  baias=0 deepseek=0
docs/STATUS_REPORT_RU.md          baias=0 deepseek=0
original-materials/START_HERE_RU.md baias=0 deepseek=0
examples/*.md                     baias=0 deepseek=0
```
`grep -ril deepseek --include='*.md'` по всему дереву (кроме original-materials) → пусто.
Версии в коде: `pyproject.toml:7 version = "0.5.0"`, `src/ai_dev_company/__init__.py:1 __version__ = "0.3.0"`, FastAPI title/version в webapp.py → "0.5.0".

## 3. Содержимое архива (`unzip -l BAIAS_Startup_Platform_v1.0.zip` — фрагмент)

```
  24044  baias-platform/README.md
   9280  baias-platform/docs/ARCHITECTURE.md
   3474  baias-platform/docs/BACKUP_RESTORE_RU.md
  11365  baias-platform/docs/GUI_AUDIT_RU.md
   8755  baias-platform/docs/GUI_RU.md
  17143  baias-platform/docs/INSTALL_LINUX_RU.md
   9737  baias-platform/docs/SECURITY.md
  17510  baias-platform/docs/STATUS_REPORT_RU.md
  17472  baias-platform/examples/b2b-client-finder-spec.md
   3685  baias-platform/examples/first_live_project_spec.md
   8230  baias-platform/original-materials/START_HERE_RU.md
  ...
   1182184 bytes, 92 files
```
Файлов `ИНСТРУКЦИЯ_BAIAS_*`, `.env`, `.env.example`, `test-results/`, `Dockerfile.executor`,
`original-materials/tehnicheskie/.pdf` — **нет**. `zipinfo -1 … | grep -i инструкц` → пусто.

## 4. Битые/несуществующие ссылки и артефакты в README.md

```
MISSING docs/B2B_AGENT_RU.md
MISSING test-results                      (README:153 — test-run-20261026.txt, company-loop-smoke-…, smoke-run-…; STATUS_REPORT_RU.md:68)
MISSING original-materials/tehnicheskoe_zadanie_ii_agenta_poisku_klientov.pdf   (README:87, README:90)
MISSING .env.example                      (README:38, INSTALL_LINUX_RU.md:24)
MISSING Dockerfile.executor               (INSTALL_LINUX_RU.md:44; SECURITY.md:27; ARCHITECTURE.md:38; cli.py:83 требует его для executor-build)
```

## 5. `.env` / `.env.example` — что удалено

Старый `.env` (BAIAS_v1.0_DeepSeek_Edition, секретов внутри не было — только пустые/шаблонные значения):
```
ADC_ROUTER_PROVIDER=deepseek
DEEPSEEK_API_KEY=
ADC_OPENROUTER_ENABLED=true
ADC_OPENROUTER_BASE_URL=https://api.deepseek.com/v1
ADC_OPENCODE_MODEL=openrouter/deepseek-chat
ADC_MODEL_ROUTES_JSON='{"default":["deepseek-chat"],"ceo":["deepseek-reasoner","deepseek-chat"],...}'
```
`.env.example` содержал, кроме того: `DEEPSEEK_API_KEY=`, `ADC_FREE_ONLY=`, `ADC_BUDGET_WARN_PERCENT=`,
`ADC_BUDGET_PAUSE_PERCENT=`, `ADC_MAX_REQUEST_TOKENS=`, `ADC_OPENCODE_RESERVE_USD=` и др.
Проверка, читает ли код `DEEPSEEK_API_KEY`: `grep -rn DEEPSEEK_API_KEY src tests scripts docs README.md` → **0 совпадений**;
`grep -rl DEEPSEEK` по всей новой сборке → **0 файлов**.

## 6. Флаги/аргументы CLI — сверка документации с argparse

Все subparser'ы (`grep -oP 'sub\.add_parser\("\K[^"]+'`):
```
agents approvals approve audit backup budget budget-reconcile budget-reservations develop doctor draft-approve
drafts executor-build extract-spec gui init lead-draft leads-export leads-import leads-list lead-status
models parallel-review plan plan-ai recover reply-classify report restore run-ready run-task setup
spec-generate status task-resolve
```
Определение `setup` (cli.py:524-526):
```
setup = sub.add_parser("setup", help="Validate OpenRouter key, select a model and configure the executor")
setup.add_argument("--skip-build", action="store_true", ...)
doctor = sub.add_parser("doctor", ...)   # --no-network
```
`grep -n 'args\.provider'` по cli.py → **0 совпадений**. Флага `--provider` в argparse НЕТ ВООБЩЕ
(в старой сборке он был объявлен, но не читался; в новой — удалён вместе с DeepSeek-ядром).

Проверка вживую:
```
$ adc setup --provider deepseek --skip-build </dev/null
adc: error: unrecognized arguments: --provider deepseek
[exit=2]
$ adc setup --help
usage: adc setup [-h] [--skip-build]
```
Прочие команды из документации существуют: `adc models --limit 20` (models.add_argument("--limit")), `adc agents`,
`adc budget`, `adc backup --output`, `adc restore --backup --confirm`, `adc audit --limit`, `adc budget-reservations --status`,
`adc budget-reconcile --actual-usd --by --reason`, `adc recover --older-than-minutes --by --confirm`, `adc task-resolve --by --reason`.

```
$ adc backup --output ./backups/t.sqlite3   → {"backup": "...", "integrity": "ok"}
  integrity_check: ok; таблицы: projects, tasks, approvals, events, spend, leads, lead_sources,
  message_drafts, agent_runs, budget_reservations → SQL из BACKUP_RESTORE_RU.md работает
$ adc doctor --no-network (пустой env) → {"ready": false, ...} exit=1
$ adc models --limit 20 (нет ADC_OPENROUTER_ENABLED) → ModelRouterError: openrouter is disabled ... exit=1
$ adc develop --name demo --spec <missing>.md → "OpenRouter не настроен. Сначала выполни adc setup." exit=2 (без traceback)
$ adc restore --backup … --confirm  → аргументы присутствуют (восстановление в тесте не выполнялось, деструктивно)
```

## 7. `adc setup` — что реально делает

cli.py:131-206: сначала `getpass("Вставь OpenRouter API key…")`, затем `router.validate_api_key()` + `router.available_models()`,
меню до 20 моделей, запись в `.env`: `OPENROUTER_API_KEY`, `ADC_OPENROUTER_ENABLED=true`,
`ADC_OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`, `ADC_MODEL_ROUTES_JSON`, `ADC_OPENCODE_MODEL=openrouter/<id>`.
Кода/веток для второго провайдера нет → требование `adc setup --provider deepseek` из «инструкции» невыполнимо.

## 8. Расхождение «инструкция говорит, код не делает»

Документ: `audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition/ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md` (224 стр., == text of `~/Загрузки/ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md.docx`).
В Загрузках есть и вторая редакция `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ_v1.0.md.docx` (~101 параграф) —
это сокращённая версия того же текста: заголовок и разделы 1-6 те же, те же «Готово (100%)» ×5, те же 188 тестов,
`adc setup --provider deepseek --skip-build`, `python scripts/test_deepseek_live.py`, `.env` DeepSeek; вырезаны таблица §6.2 REST API
и Python-примеры §6.3 (поэтому в ней нет `PUT …/keys`, `total_inflow`). Обе редакции описывают продукт,
которого в архиве нет.

Ключевые расхождения (стр. → факт):
| # | Утверждение | Факт |
|---|---|---|
| A | ст.1: «188 автоматических тестов (0 failed)» + `test_deepseek_live.py` | 185 passed (TEST_AUDIT / STARTUP_INVENTORY); скрипта нет в архиве |
| B | ст.10-26: 5× «Готово (100%)» | отделы не подключены в живой путь, `coordinate_task` — заглушка (CODE_AUDIT) |
| C | ст.23-27, §2: две сборки, `ADC_ROUTER_PROVIDER=deepseek`, `DEEPSEEK_API_KEY` | в архиве одна сборка, `router.py:48` допускает только `openrouter`/`omniroute` |
| D | ст.71: «в корне … уже лежит преднастроенный файл `.env`» | в архиве ни `.env`, ни `.env.example` |
| E | ст.88: `python scripts/test_deepseek_live.py` | файла нет (`scripts/` = opencode_proxy_bridge.py, smoke_cli.py, smoke_gui.py) |
| F | ст.100: `adc setup --provider deepseek --skip-build` | exit 2, «unrecognized arguments» |
| G | ст.103: список моделей «1. deepseek-chat, 2. deepseek-reasoner» | меню строится из каталога OpenRouter |
| H | §6.1: в «Настройках» переключение **OpenRouter / DeepSeek API / OmniRoute** | `web/index.html:92` — только `omniroute` и `openrouter` (6 + 1 вхождение строки deepseek в web/ — 0) |
| I | §6.2: `PUT /api/baias/companies/{id}/keys` | `company_ceo_and_api.py:2193 @router.post(..., status_code=201)`; вживую PUT→405, POST→201 |
| J | §6.3: `clean = scrubber.scrub(text); print(clean.scrubbed_text)` | `scrub()` → tuple; `AttributeError: 'tuple' object has no attribute 'scrubbed_text'` |
| K | §6.3: `print(statement.total_inflow, …)` | поля нет: `AttributeError`; есть `total_income` |
| L | §1: PIIScrubber «ИНН, СНИЛС, паспорта, …, карты» | `quality_and_privacy.py:33-163`: INN/ACCOUNT(40702/40802/40817/30101)/PHONE/EMAIL/PERSON; SNILS/card — 0 вхождений |
| M | §1: «календарь ФНС 2026», «гипотезы ICE/RICE», «ОКВЭД», «ТЗ по ГОСТ 34 / IEEE 830» | grep ICE/RICE, ОКВЭД, ГОСТ, IEEE в departments_*.py → 0 |
| N | §6.3: комментарий «…[FIO_1], [INN_1], [PHONE_1]» | фактически `<PERSON_1>, <INN_1>, <PHONE_1>` |

Живая проверка §6.3:
```
scrub -> tuple | has scrubbed_text attr: False
actual scrub() output: ('Клиент <PERSON_1>, ИНН <INN_1>, тел. <PHONE_1>', {'<PHONE_1>': '+7 (999) …', …})
doc sample A) FAIL AttributeError 'tuple' object has no attribute 'scrubbed_text'
statement B) parsed: total_income=0 total_expense=0 closing=0.0  (документированный CSV без direction/ФИО — 0 операций)
doc sample B) FAIL on total_inflow: AttributeError 'BankStatementResult' object has no attribute 'total_inflow'
BankStatementResult fields: ['account_number','opening_balance','total_income','total_expense',
 'closing_balance','calculated_closing_balance','is_balanced','operations']
```
Ответ на вопрос пункта (4) контракта: `scrub_with_result()` — корректное имя API и оно работает, но **документация использует
`scrub()`**; `total_income` — корректное поле, документация пишет `total_inflow`. Код не менялся (файл побайтно идентичен старой сборке),
документ не правился → разрыв сохранён.

## 9. Live-прогон Rust API по примеру инструкции §6.2 (uvicorn, create_app, порт 8799)

```
GET  /api/baias/modes                 → 200 {"modes":[{"code":"A","slug":"startup_from_scratch",...}]}
GET  /api/health                      → 200 {"app":"ok","openrouter":"not_configured","opencode_available":false,...}
POST /api/baias/companies             → 201 (пример curl — формула верна)
POST /api/baias/pricing/quote         → 200 gross_total_usd=3240.0, discount 30%, final_total_usd=2268.0
POST /api/baias/companies/my_startup/tasks  → 201 (lead=finance, participants=[accounting], status=QUEUED)
POST /api/baias/companies/my_startup/assistant-cycle → 200 (summary_id, execution_context.provider=deepseek из ключа)
PUT  /api/baias/companies/my_startup/keys  → 405   ← ровно то, что обещает инструкция
POST /api/baias/companies/my_startup/keys  → 201
```
Опции провайдера в GUI: `web/index.html:92` — только `omniroute` и `openrouter`. DeepSeek-провайдер удалён вместе с подсистемой.

Проба защиты GUI (документирована в GUI_RU.md:60 / GUI_AUDIT_RU.md:21 «проверка Origin для изменяющих запросов»):
```
POST /api/baias/companies с Origin: http://evil.example → 500 Internal Server Error (ожидалось 403)
POST /api/baias/companies без Origin                    → 201
POST /api/projects        с Origin: http://evil.example → 500 Internal Server Error
GET  /api/health → CSP: default-src 'self'; script-src 'self'; …  (общий app.middleware скрывает 403)
```
→ запрос отклоняется (данные не меняются), но код ответа не тот, который подразумевает документация.

## 10. Статусы документов (сверка с кодом)

- STATUS_REPORT_RU.md (26 окт., «0.4.2», «85 тестов»), :43 «Веб-панель, аутентификация/RBAC — НЕ РЕАЛИЗОВАНО» vs
  webapp.py 1198 строк, `HTTPBasic` (webapp.py:425-441), 20 `@app.*` роутов + 10 роутов `/api/baias`.
- GUI_AUDIT_RU.md:41,73 «единый полный pytest нельзя объявить успешно завершённым», «112 тестов» vs факт 185 passed одним прогоном
  (TEST_AUDIT/STARTUP_INVENTORY повторяли прогон несколько раз).
- ARCHITECTURE.md:1 «Архитектура AI Dev Company 0.4.2», :54 «no … web UI» — при наличии GUI.
- SECURITY.md:1 «0.4.2», :14 ссылка на `.env.example`; ни один из 8 документов не упоминает `/api/baias` (0 совпадений «baias»).
- INSTALL_LINUX_RU.md: 0 упоминаний BAIAS/DeepSeek; `cp .env.example .env` (:24) — файла нет → sh-скрипт блока остановится;
  `adc models --limit 20` (:49) падает без настроенного провайдера; ссылки GUI_RU/BACKUP_RESTORE_RU/STATUS_REPORT_RU живые.

## 11. Прочее

- `pyproject.toml`: extras `dev`, `pdf`, `gui`, `all` — есть; `requires-python = ">=3.11"`. Команда INSTALL :23 `pip install -e '.[all]'`
  синтаксически корректна; **офлайн-наблюдение (не дефект сборки)**: `pip install -e` требует `setuptools>=68` из сети, в офлайн-venv
  pip падает `BackendUnavailable: Cannot import 'setuptools.build_meta'` → документированному «сразу после установки pytest» нужна сеть.
- `docker-compose.yml`: `adc` c `env_file: [.env]` (без `.env` → сбой старта), профили `manual`/`test`; `Dockerfile` копирует docs/examples/tests.
- `examples/first_live_project_spec.md` (30 стр.) — внутренне согласованный smoke-ТЗ (`ADC_NOTES_DB`, unittest, без интернета).
- `examples/b2b-client-finder-spec.md` — текст ТЗ из PDF, честно помечен «сверьте с оригиналом»; исходный PDF в архив не положен.
- `original-materials/START_HERE_RU.md` ссылается на `ai-dev-company-mvp-0.2.zip`, которого в архиве нет (есть распакованная копия).
