# BAIAS Startup Platform v1.0 — инвентарь сборки и сверка с прошлым аудитом (t1)

**Статус:** задача t1 (inventory), исполнитель `code-auditor`, attempt `d5e10903`.
**Дата:** 2026-11-05.

## Объект

| | Путь | Файлов | Байт | Строк |
|---|---|---|---|---|
| Новая сборка | `audit/startup-platform/baias-platform/` (из `~/Загрузки/BAIAS_Startup_Platform_v1.0.zip`, sha256 `43a15ed0…1397b4`, 336 407 B) | **92** | **1 182 184** | **20 983** |
| Прошлая сборка | `audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition/` | 173 | 2 972 870 | — |
| Прошлые отчёты | `audit/CODE_AUDIT.md`, `SECURITY_AUDIT.md`, `TEST_AUDIT.md`, `DOCS_AUDIT.md` | — | — | — |

Внутри архива ровно 92 записи — **совпадает** с количеством файлов в распакованной папке. Архив — чистый артефакт (нет `__pycache__`, `.pytest_cache`, `.env`, `egg-info` кроме `src/ai_dev_company.egg-info/`).

### Разбивка по группам (новая сборка)

| Группа | Файлов | Байт | Строк |
|---|---|---|---|
| `src/` (27 `.py` + 3 `web/*` + 6 `egg-info`) | 36 | 763 125 | 13 940 |
| `tests/` (18 `.py`) | 18 | 221 769 | 4 644 |
| `scripts/` (3 `.py`) | 3 | 12 819 | 299 |
| `docs/` (7 `.md`) | 7 | 77 264 | 600 |
| `examples/` | 4 | 22 148 | 316 |
| `original-materials/` | 20 | 58 218 | 930 |
| корень (`README.md`, `pyproject.toml`, `Dockerfile`, `docker-compose.yml`) | 4 | 26 841 | 254 |

Python-код: `src` 13 111 строк / 27 файлов, `tests` 4 631 / 18, `scripts` 296 / 3. Документация: 593 строки в `docs/` + 152 строки `README.md`.

### Полный инвентарь (файл · байт · строк)

```
./docker-compose.yml                              1314      51
./Dockerfile                                       632      19
./README.md                                      24044     153
./pyproject.toml                                   851      31
./docs/ARCHITECTURE.md                            9280      56
./docs/BACKUP_RESTORE_RU.md                       3474      43
./docs/GUI_AUDIT_RU.md                           11365      73
./docs/GUI_RU.md                                  8755      72
./docs/INSTALL_LINUX_RU.md                       17143     223
./docs/SECURITY.md                                9737      39
./docs/STATUS_REPORT_RU.md                       17510      94
./examples/b2b-client-finder-spec.md             17472     274
./examples/first_live_project_spec.md             3685      31
./examples/icp.sample.json                         378       8
./examples/leads.sample.csv                        613       4
./original-materials/START_HERE_RU.md             8230      55
./original-materials/ai-dev-company-mvp-0.2/… (19 файлов)  49 988   875
./scripts/opencode_proxy_bridge.py                4923     131
./scripts/smoke_cli.py                            4488      85
./scripts/smoke_gui.py                            3408      83
./src/ai_dev_company/__init__.py                    21       1
./src/ai_dev_company/agents.py                    2912      55
./src/ai_dev_company/ai_planner.py               14187     220
./src/ai_dev_company/approvals.py                 1194      19
./src/ai_dev_company/backup.py                    2274      54
./src/ai_dev_company/baias_core.py               66843    1653
./src/ai_dev_company/budget.py                   10634     176
./src/ai_dev_company/cli.py                      51387     810
./src/ai_dev_company/company_ceo_and_api.py      96161    2303
./src/ai_dev_company/config.py                    4056      83
./src/ai_dev_company/db.py                        6359     118
./src/ai_dev_company/departments_dev_it.py       81780    1860
./src/ai_dev_company/departments_fin_acc.py      39518     914
./src/ai_dev_company/git_workspace.py             8157     182
./src/ai_dev_company/leads.py                    26806     403
./src/ai_dev_company/omniroute_free.py            846      22
./src/ai_dev_company/opencode.py                 12664     196
./src/ai_dev_company/openrouter_proxy.py         20390     400
./src/ai_dev_company/orchestrator.py             34774     536
./src/ai_dev_company/planner.py                   2512      29
./src/ai_dev_company/quality_and_privacy.py      59475    1317
./src/ai_dev_company/recovery.py                  3611      75
./src/ai_dev_company/router.py                   18914     323
./src/ai_dev_company/security.py                   828      21
./src/ai_dev_company/service.py                   8103     129
./src/ai_dev_company/specs.py                      1713      40
./src/ai_dev_company/web/app.css                 23603       4
./src/ai_dev_company/web/app.js                  40948     435
./src/ai_dev_company/webapp.py                   75372    1199
./src/ai_dev_company/web/index.html              23891     133
./src/ai_dev_company.egg-info/{PKG-INFO 21534/167, SOURCES.txt 1343/45,
    requires.txt 217/19, entry_points.txt 84/3, top_level.txt 14/1, dependency_links.txt 0/1}
./tests/test_ai_planner.py                       11085     222
./tests/test_b2b.py                               7792     167
./tests/test_backup_agents.py                     1361      32
./tests/test_baias_core.py                       23702     570
./tests/test_budget_router.py                    15916     289
./tests/test_cli_exit_codes.py                    8039     161
./tests/test_company_ceo_and_api.py              23248     544
./tests/test_company_loop.py                     11838     213
./tests/test_core.py                              2985      72
./tests/test_departments_dev_it.py               21326     485
./tests/test_departments_fin_acc.py              11349     228
./tests/test_git_workspace_safety.py              2691      64
./tests/test_gui.py                              20101     399
./tests/test_orchestrator.py                     13689     278
./tests/test_quality_and_privacy.py              17749     408
./tests/test_recovery.py                          5564      95
./tests/test_setup_proxy.py                      20496     363
./tests/test_task_resolve.py                      2838      59
```

Числа строк — фактическое число строк в файле (` wc -l ` плюс 1, если файл не заканчивается переводом строки); поэтому они на 1 больше вывода `wc -l` из первого прогона.
 Машиночитаемая версия — `audit/_raw/inventory/new_inventory.tsv`, списки файлов — `old_files.txt` / `new_files.txt` / `common_files.txt`, все diff'ы — `audit/_raw/inventory/diffs/*.diff`.

## 1. Удалено / добавлено относительно прошлой сборки

**Добавлено: ничего** (`comm -13` пуст).

**Удалено (содержательные файлы, 6):**

| Путь | Что это | Оценка |
|---|---|---|
| `.env` | реальный env-файл в прошлом zip (см. S-01 прошлого аудита) | ✅ закрывает S-01 |
| `.env.example` | шаблон env | ⚠️ **удалён, но на него ссылаются README и docs/INSTALL_LINUX_RU.md** (см. F-01) |
| `src/ai_dev_company/deepseek_direct.py` | каталог моделей/цен DeepSeek + фабрика маршрутов (44 строки) | ✅ осознанный откат (см. §3) |
| `scripts/test_deepseek_live.py` | самопроверка живого DeepSeek API | ✅ вместе с функциональностью |
| `tests/test_deepseek_provider.py` | 3 теста DeepSeek-провайдера (`test_deepseek_router_validates_models_and_completes_without_openrouter_fields`, `test_deepseek_task_proxy_learns_fallback_price_and_strips_usage_param`, `test_settings_from_env_auto_configures_deepseek`) | ✅ удалены вместе с кодом; вместо них ничего не добавлено |
| `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md` | **отдельная русская инструкция**, добавленная в прошлой сборке 17:49 | ⚠️ на неё не было ссылок из README, но её потеря уменьшает комплект документации (см. §5) |

**Удалён мусор (не учитывается как изменение кода):** 53 `.pyc` в `src/ai_dev_company/__pycache__`, `scripts/__pycache__`, `tests/__pycache__`; весь `.pytest_cache/`.

Итог: 173 − 81 мусорных − 6 содержательных = 86; из них +6 `egg-info` → 92. Арифметика сходится.

## 2. Изменённые файлы (построчная сверка)

Изменены ровно **7** файлов — совпадает с ожиданием задачи. Остальные 85 общих файлов побайтно идентичны (проверено `cmp -s` по каждому; mtime у части файлов разный, но содержимое одно — копирование/перепаковка).

| Файл | Строк было → стало | Байт было → стало | Строк diff (−/+) |
|---|---|---|---|
| `src/ai_dev_company/config.py` | 97 → 82 | 5 229 → 4 056 | 22 / 7 |
| `src/ai_dev_company/router.py` | 344 → 322 | 20 399 → 18 914 | 26 / 10 |
| `src/ai_dev_company/openrouter_proxy.py` | 407 → 399 | 20 986 → 20 390 | 16 / 6 |
| `src/ai_dev_company/webapp.py` | 1210 → 1198 | 76 463 → 75 372 | 22 / 10 |
| `src/ai_dev_company/cli.py` | 810 → 809 | 51 563 → 51 387 | 2 / 1 |
| `src/ai_dev_company/web/app.js` | 436 → 434 | 41 337 → 40 948 | 7 / 5 |
| `src/ai_dev_company/web/index.html` | 132 → 132 | 23 987 → 23 891 | 1 / 1 |

**Общий смысл всех 7 правок — ровно один:** демонтаж добавленной в прошлой сборке подсистемы «прямое подключение DeepSeek API» (`router_provider=deepseek`) и возврат к двум шлюзам — `openrouter` и `omniroute`. Никаких новых возможностей не добавлено; это чистый откат (revert) DeepSeek-ветки. Функционального прироста относительно **первой** (v0.4.2-ориентированной) линии кода нет.

### 2.1 `config.py` (главная правка)
- Убраны дефолты `openrouter_base_url="https://api.deepseek.com/v1"` и `router_provider="deepseek"` → возвращены `https://openrouter.ai/api/v1` / `openrouter`.
- Полностью удалён блок `from .deepseek_direct import …` и вся автовыборка провайдера из `DEEPSEEK_API_KEY`/`OPENROUTER_API_KEY`, `default_base`, `default_routes`, подстановка `opencode_model = f"openrouter/{DEEPSEEK_DEFAULT_MODEL}"`, `enabled_default`.
- Теперь: `opencode_model=os.getenv("ADC_OPENCODE_MODEL","")`, `openrouter_enabled=_bool(...,False)`, `openrouter_api_key=os.getenv("OPENROUTER_API_KEY","")`, `router_provider=os.getenv("ADC_ROUTER_PROVIDER","openrouter")`, `model_routes_json` по умолчанию `"{}"`.
- Побочный эффект (плюс): `openrouter_api_key` больше не принимает значение из `DEEPSEEK_API_KEY`, т.е. кириллический плейсхолдер из старого `.env` больше не может стать ключом — частично снимает S-02 прошлого аудита. Минус: ключ теперь **не** `.strip()`, а значение `router_provider` по-прежнему нормализуется.
- Побочный риск: `ADC_ROUTER_PROVIDER` теперь берётся из env как есть; `.env` от прошлой сборки (или любой чужой) со значением `deepseek` теперь даёт `router_provider="deepseek"` → конфликт с валидацией в §2.2 (см. F-02).

### 2.2 `router.py`
- Удалён импорт `DEEPSEEK_MODEL_IDS, DEEPSEEK_MODEL_SPECS`.
- Валидация провайдера сужена: было `{"openrouter","omniroute","deepseek"}` и текст ошибки `must be 'openrouter', 'omniroute', or 'deepseek'`; стало `{"openrouter","omniroute"}` / `must be 'openrouter' or 'omniroute'`.
- `_model_catalog`: удалено «обогащение» каталога моделями и ценами DeepSeek; `catalog = {id: row}` вместо `{id: dict(row)}`.
- `validate_api_key`: удалена DeepSeek-ветка (проверка `deepseek-chat`/`deepseek-reasoner` в `/models`).
- `complete`: тело запроса собирается инлайн и всегда содержит `"usage": {"include": True}` (раньше DeepSeek-ветка его не добавляла). Семантика остальных защит (fail-closed на отсутствии цены `:198-207`, conservative retention при unknown usage `:269-279,300-307`, бюджетная резервация `:254-257`) **не тронута** — это сильная часть, сохранена.

### 2.3 `openrouter_proxy.py`
- Удалён импорт `DEEPSEEK_MODEL_SPECS`; валидация провайдера сужена до `{"openrouter","omniroute"}`.
- Удалена ветка «DeepSeek: доверять захардкоженным ценам, если каталог их не дал, и отключить обязательное требование `tools`». Теперь **всегда** требуется `supported_parameters` с `tools` и опубликованные `pricing.prompt/completion` — это возврат к более строгой (fail-closed) политике для песочницы OpenCode.
- В `_handle` тело запроса всегда получает `"usage": {"include": True}`.

### 2.4 `webapp.py`
- Удалён импорт `deepseek_direct` (3 константы); из `_safe_error` регэксп оставлен только для `openrouter_api_key` (маска `deepseek_api_key` удалена вместе с переменной).
- `gateway_name` в 3 местах схлопнут: `"OmniRoute" if omniroute else "OpenRouter"`.
- В `/api/settings/test` убран DeepSeek-текст успешной проверки.
- Валидация `router_provider` в теле настроек: `{"openrouter","omniroute","deepseek"}` → `{"openrouter","omniroute"}`; HTTP 422 текст «Шлюз должен быть OpenRouter или OmniRoute».
- `default_base` без DeepSeek; из записи `.env` убраны `DEEPSEEK_API_KEY` и `ADC_MODEL_ROUTES_JSON` для DeepSeek; из списков `updated_keys` убран `DEEPSEEK_API_KEY`.

### 2.5 `cli.py`
- У подкоманды `adc setup` удалён аргумент `--provider` (choices `openrouter/omniroute/deepseek`) и уточнён help («Validate OpenRouter key…»).
- Поведение `_setup_command` не менялось: команда и раньше хардкодила OpenRouter (`_write_env_settings` пишет `ADC_OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`), так что удаление ключа командной строки — честная синхронизация справки с фактическим поведением.

### 2.6 `web/app.js`
- При загрузке настроек убран дефолт `https://api.deepseek.com/v1`.
- Обработчик `change` у селекта провайдера: вместо перебора `knownDefaults` из 4 URL — два явных условия (omniroute↔openrouter); убраны подсказки про DeepSeek-ключ и модели `deepseek-reasoner/chat`.

### 2.7 `web/index.html`
- Из `<select id="router-provider">` удалён `<option value="deepseek">`; порядок опций изменён (сначала OmniRoute, затем OpenRouter).

## 3. Удаление `deepseek_direct` — кто импортировал и не сломалось ли

**Импортёры в прошлой сборке (grep, без `__pycache__`):**
`tests/test_deepseek_provider.py:14`, `scripts/test_deepseek_live.py:25`, `src/ai_dev_company/openrouter_proxy.py:23`, `src/ai_dev_company/config.py:59` (локальный импорт в `from_env`), `src/ai_dev_company/router.py:19`, `src/ai_dev_company/webapp.py:38`. Все 6 удалены или почищены.

**Проверки в новой сборке:**
1. `grep -i deepseek` по всем 92 файлам (включая docs, examples, egg-info) → **0 совпадений**. Подсистема вычищена полностью, «сиротских» импортов и битых констант нет.
2. AST-проверка всех 27 модулей `src/ai_dev_company`: ни один относительный импорт не указывает на отсутствующий модуль.
3. Реальный импорт: `importlib.import_module` для всех 26 подмодулей пакета → **26 OK, 0 FAILED** (в venv `audit/.venv` с `PYTHONPATH=src`; пакет с зависимостями fastapi/pydantic/pypdf установлен).
4. Матрица «сломалось ли что-то»:
   - `config.py` — импорт удалён, логика переписана ✅;
   - `router.py` — импорт и все 3 использования удалены ✅;
   - `openrouter_proxy.py` — импорт и обе ветки удалены ✅;
   - `webapp.py` — импорт и все использования удалены ✅;
   - `tests/test_deepseek_provider.py` и `scripts/test_deepseek_live.py` — удалены целиком ✅;
   - ни один **оставшийся** файл (в т.ч. `opencode.py`, `orchestrator.py`, `company_ceo_and_api.py`, `baias_core.py`, smoke-скрипты, `pyproject.toml`, `Dockerfile`, `docker-compose.yml`) на `deepseek_direct` или `DEEPSEEK_*` не ссылается ✅;
   - `src/ai_dev_company.egg-info/SOURCES.txt` упоминания не содержит ✅.
5. **Прогон тестов** (проверочный, для верификации удаления — полный тест-аудит отдельной задачей): `PYTHONPATH=src pytest -q -p no:cacheprovider` → **185 passed, 14 subtests passed, 0 failed, 16.72 s** (прошлая сборка: 188 passed). Разница −3 = ровно три удалённых теста DeepSeek-провайдера. Артефакты прогона (`__pycache__`, `.inventory-run`) удалены, папка возвращена к 92 файлам.

**Вывод:** удаление `deepseek_direct` выполнено консистентно, ничего не сломано.

## 4. Сверка с прошлым аудитом — что закрыто и что осталось

Прошлые отчёты: `CODE_AUDIT.md` (C-01…C-10), `SECURITY_AUDIT.md` (S-00…S-18), `TEST_AUDIT.md`, `DOCS_AUDIT.md`.

| ID | Находка прошлого аудита | Статус в v1.0 | Основание |
|---|---|---|---|
| S-00 | DeepSeek-плейсхолдер в `.env` | ✅ закрыто | `.env` в архиве нет, `deepseek` в сборке не встречается |
| S-01 | `.env` в публикуемом zip; нет корневого `.gitignore` | ◐ частично | `.env` и `.pytest_cache`/`__pycache__` убраны ✅; корневого `.gitignore` по-прежнему **нет**; `docs/SECURITY.md:14` и так ссылался на `.gitignore`, которого нет в сборке |
| S-02 | Плейсхолдер принимается за ключ; `ADC_OPENROUTER_ENABLED=true` в шаблоне | ◐ частично | ключ DeepSeek больше не подставляется в `openrouter_api_key` ✅; но `.env.example` удалён (был единственным носителем `ADC_OPENROUTER_ENABLED`), а `<select>` в GUI имеет first-option `omniroute` при js-дефолте `openrouter` — рассинхрон (F-03) |
| S-03 | Чужие `.pyc` в `original-materials/` | ✅ закрыто | в `original-materials/` только 20 текстовых файлов |
| S-04 | `_safe_error` не маскирует обычные `sk-…` | ❌ не исправлено | `webapp.py:98-104`: только `openrouter_api_key=`, `Bearer`, `sk-or-v1-`; DeepSeek-ветка удалена, общий `sk-[A-Za-z0-9_-]{8,}` так и не добавлен |
| S-05 / C-04 | fallback мастер-ключ `baias-default-platform-master-secret-…`, самописная криптосхема | ❌ не исправлено | `company_ceo_and_api.py` побайтно идентичен прошлой сборке |
| S-06/S-06b | approvals и `/api/baias/*` без второго фактора/ролей | ❌ не исправлено | `webapp.py` в этой части не менялся |
| S-07 | нет retry/backoff, rate limiter | ❌ не исправлено | `router.py` в этой части не менялся |
| S-08 | произвольный `base_url` (в т.ч. `http://`) | ◐ сужено | DeepSeek-URL больше не подставляются по умолчанию, но валидация «любой http(s)-хост без credentials» осталась (`webapp.py:1004-1006`) |
| S-09…S-13, S-17, S-18 | прочие medium/low | ❌ не исправлено | файлы вне 7 изменённых идентичны |
| S-14 | нет `Dockerfile.executor`, хотя `adc setup`/`adc executor-build` его требуют | ❌ не исправлено | в сборке `Dockerfile.executor` **отсутствует**; `cli.py:83-87` падает на нём |
| S-15 | самописное шифрование вместо AES-GCM | ❌ не исправлено | см. S-05 |
| S-16 | нет `.dockerignore`, digest-пиннинга | ❌ не исправлено | `Dockerfile`/`pyproject.toml` идентичны |
| C-01…C-03, C-05…C-10 | архитектурные/корректностные находки кода (два ядра, заглушка `coordinate_task`, выдуманные метрики, вымышленные рыночные данные, арифметика fin_acc, устаревшие ставки, зашитая дата, фиктивные согласования) | ❌ не исправлено | `baias_core.py`, `company_ceo_and_api.py`, `departments_*.py`, `quality_and_privacy.py`, `orchestrator.py`, `budget.py`, `leads.py` — побайтно идентичны |
| C-09 (частично) | устаревшие цены/модели DeepSeek | ✅ закрыто | модуль удалён |
| — (TEST_AUDIT) | `__pycache__`/`.pytest_cache` в архиве | ✅ закрыто | 92 файла, мусора нет |
| — (DOCS_AUDIT) | `ИНСТРУКЦИЯ…md` | ⚠ регресс | файл удалён, отдельной замены нет |

Итог сверки: **полностью закрыты 5 пунктов** (S-00, S-03, часть S-01, часть C-09, мусор из TEST_AUDIT), **частично 3** (S-01, S-02, S-08), **не исправлено 15+** (все blocker/high по коду и большинство security medium). Блокер публикации прошлой сборки (`.env` в zip) — закрыт.

## 5. Новые находки, обнаруженные при инвентаризации

**F-01 [high] Серьёзный дефект комплектации: `.env.example` удалён, но установка на него опирается.**
В сборке нет `.env.example` (и не было в zip — 92 записи, проверено `unzip -l`). При этом:
- `README.md:38` — `cp .env.example .env`;
- `docs/INSTALL_LINUX_RU.md:24` — `cp .env.example .env`;
- `docs/SECURITY.md:14` и `docs/STATUS_REPORT_RU.md:61` утверждают, что `.env.example` **присутствует** в финальном ZIP («`.env` отсутствует, `.env.example` присутствует» — PASS).

Следствие: документированная установка на чистой машине ломается на первой же команде конфигурации (`cp: cannot stat '.env.example'`), а отчёт STATUS_REPORT_RU.md содержит ложное утверждение о состоянии артефакта. Docker-compose тоже требует `env_file: [.env]` (`docker-compose.yml:9`). Дефолты в `Settings.from_env()` зашиты, поэтому после ручного `touch .env` система поднимается, но это не документированный путь. **Это регресс относительно прошлой сборки** (там `.env.example` был, правда вместе с утёкшим `.env`).
*Исправление:* вернуть `.env.example` (шаблон без секретов, `ADC_OPENROUTER_ENABLED=false`), обновить STATUS_REPORT_RU.

**F-02 [medium] `ADC_ROUTER_PROVIDER=deepseek` в чужом `.env` даёт неаппетитный traceback.**
`Settings.from_env()` возвращает провайдера как есть (`config.py:78`), а `OpenRouterClient.__init__` (`router.py:47-48`) и `OpenRouterTaskProxy` бросают `ValueError("ADC_ROUTER_PROVIDER must be 'openrouter' or 'omniroute'")`. Воспроизведено: при `ADC_ROUTER_PROVIDER=deepseek` любая CLI-команда падает на старте с `ValueError`, без подсказки, что нужно убрать старую переменную. Для пользователя, обновляющегося с прошлой сборки (где `.env` писал `ADC_ROUTER_PROVIDER=deepseek`), это выглядит как поломка. Миграционная заметка отсутствует.
*Исправление:* в `from_env()` нормализовать/отклонить устаревшее значение с понятным сообщением (`ADC_ROUTER_PROVIDER=deepseek больше не поддерживается, задайте openrouter`), добавить раздел «обновление с прошлой версии» в INSTALL_LINUX_RU.

**F-03 [low] Рассинхрон порядка провайдеров в GUI.** `web/index.html` — первый `<option>` теперь `omniroute`, а `app.js:250` и `config.py` по умолчанию дают `openrouter`. При первом открытии настроек селект покажет OmniRoute, а поле адреса и модель — OpenRouter. Явной ошибки нет (значение выставляется из `s.router_provider`, `app.js:250`), но при сохранении формы без выбора провайдера пользователь может не заметить, какой шлюз выбран. Рекомендуется оставить `openrouter` первым (он дефолтный).

**F-04 [info] Устаревшая/противоречивая документация.** `docs/STATUS_REPORT_RU.md` — это отчёт от 26 октября 2026 про «AI Dev Company 0.4.2, 85 тестов», не пересобиранный под v1.0 (текущий прогон — 185 passed). Также `docs/INSTALL_LINUX_RU.md:44` ссылается на отсутствующий `Dockerfile.executor` (S-14), а `web/app.js:254` в подсказке пишет «ключ выбранного шлюза» — после удаления DeepSeek ветвления не осталось. Для DOCS-аудита: цифры в STATUS_REPORT_RU не соответствуют артефакту.

**F-05 [info] `src/ai_dev_company.egg-info/` остался в сборке** (6 файлов, 23 KB). Не секретен, но это артефакт сборки в публикуемом архиве (для сравнения, `SOURCES.txt` не содержит `departments_*.py`, `baias_core.py`, `quality_and_privacy.py`, `company_ceo_and_api.py` — т.е. список пакета неактуален относительно `src/`). Рекомендация — вычистить из дистрибутива.

## 6. Что проверить дальше (для капитана)

1. **F-01** — до всего остального: без `.env.example` документированная установка не воспроизводится.
2. Сверка документации с фактическим артефактом (STATUS_REPORT_RU, INSTALL, README) — это DOCS-задача, но факты здесь.
3. Повторная проверка S-04/S-05/S-14/S-16 — они прямо влияют на публикацию.
4. Все находки C-* по коду (два ядра, заглушки, выдуманные данные) — **в силе без изменений**; новая сборка их не касалась.

## Приложение: как воспроизвести

```bash
cd audit
OLD=baias-deepseek/BAIAS_v1.0_DeepSeek_Edition
NEW=startup-platform/baias-platform
(cd $OLD && find . -type f | sort) > _raw/inventory/old_files.txt
(cd $NEW && find . -type f | sort) > _raw/inventory/new_files.txt
comm -23 _raw/inventory/old_files.txt _raw/inventory/new_files.txt   # удалено
comm -13 _raw/inventory/old_files.txt _raw/inventory/new_files.txt   # добавлено
comm -12 _raw/inventory/old_files.txt _raw/inventory/new_files.txt > _raw/inventory/common_files.txt
while IFS= read -r f; do rel=${f#./}; cmp -s "$OLD/$rel" "$NEW/$rel" || echo "CHANGED $rel"; done < _raw/inventory/common_files.txt
for rel in src/ai_dev_company/{config,router,openrouter_proxy,webapp,cli}.py src/ai_dev_company/web/{app.js,index.html}; do
  diff -u "$OLD/$rel" "$NEW/$rel" > _raw/inventory/diffs/$(basename "$rel").diff; done
grep -rni deepseek $NEW   # 0 совпадений
cd $NEW && PYTHONPATH=src ../../.venv/bin/python -c "import importlib,pkgutil,ai_dev_company; [importlib.import_module('ai_dev_company.'+m.name) for m in pkgutil.iter_modules(ai_dev_company.__path__)]"
PYTHONPATH=src ../../.venv/bin/python -m pytest -q -p no:cacheprovider   # 185 passed
```
