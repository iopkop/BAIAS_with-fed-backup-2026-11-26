# Аудит тестов и воспроизводимости — BAIAS v1.0 DeepSeek Edition

Агент: `test-auditor` (задача t4) · дата: 2026-11-05
Артефакт: `audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition` (sha256 архива `44af61a5…add6c`).
Все прогоны — **офлайн** (без сети, без реального `DEEPSEEK_API_KEY`, без платных вызовов), в очищенной копии
`audit/_work_t4/pkg` (удалены `__pycache__`, `.pytest_cache`, `src/ai_dev_company.egg-info`).
Сырые логи: `audit/_raw/pytest_offline.txt`, `pytest_repeat_{1,2}.txt`, `pytest_spaced_path.txt`,
`smoke_help.txt`, `cli_runs.txt`, `live_script_no_key.txt`, `module_ref_matrix.txt`, `api_ref_coverage.txt`,
`pytest_net_markers.txt`, `pytest_per_file.txt`.

---

## 0. Резюме

| Вопрос | Вердикт |
|---|---|
| Есть ли тесты | Да, 19 файлов, **4 801 строка**, **188 тестов + 14 subtests** |
| Реально проходят? | **Да: 188 passed, 0 failed, exit 0** — воспроизведено 4 раза (чистая копия ×3 + путь с пробелами/кириллицей ×1) |
| Нужна сеть/ключи? | Нет. Весь сетевой I/O замокан (`monkeypatch.setattr("urllib.request.urlopen", …)`, локальные mock-серверы) |
| Покрытие — измерено? | **Плагина `coverage`/`pytest-cov` нет** (и ставить нельзя), покрытие оценено структурно (см. §5) |
| Оценка тестового покрытия | **7.5 / 10** |
| Риск «не воспроизводится» | **Низкий-средний**: тесты и smoke воспроизводятся; риск в ручной установке (нет lock-файла), Docker/OpenCode и live-контуре, и в том, что **DeepSeek-специфичная конфигурация тестами почти не покрыта** |

---

## 1. Инвентарь тестового хозяйства

| Артефакт | Строк | Тип | Запуск |
|---|---:|---|---|
| `tests/` (19 файлов `test_*.py`) | 4 801 | pytest (14 файлов) + `unittest.TestCase` (5 файлов) | `pytest -q` (из `pyproject.toml`: `testpaths=["tests"]`, `pythonpath=["src"]`) |
| `tests/test_core.py` | 71 | унаследован из MVP 0.2 — **побайтно идентичен** `original-materials/.../tests/test_core.py` (`diff` пуст) | как pytest |
| `scripts/smoke_cli.py` | 85 | сквозной офлайн-smoke CLI (init→plan→leads→draft→backup/restore) | `python scripts/smoke_cli.py` |
| `scripts/smoke_gui.py` | 83 | поднимает **настоящий** uvicorn на 127.0.0.1:0 и бьёт 4 HTTP-роута | `python scripts/smoke_gui.py` |
| `scripts/test_deepseek_live.py` | 103 | «живой» тест DeepSeek API; **часть [1/2] офлайн**, часть [2/2] — платный сетевой вызов | `python scripts/test_deepseek_live.py` |
| `tests/conftest.py` | — | **отсутствует** | — |
| `coverage` / `pytest-cov` | — | **не заявлены и не установлены** | — |

`docker-compose.yml` содержит сервис `tests` (profile `test`), запускающий `pytest -q -p no:cacheprovider`
в read-only контейнере — это единственный «бэггинг» тестов, но он требует Docker (на машине аудита отсутствует).

Распределение (после параметризации):

```
test_gui 28 · test_ai_planner 22 · test_baias_core 20 · test_budget_router 16 · test_quality_and_privacy 14
test_setup_proxy 13 · test_company_ceo_and_api 11 · test_b2b 10 · test_departments_dev_it 9 · test_orchestrator 8
test_core 8 · test_departments_fin_acc 7 · test_cli_exit_codes 7 · test_recovery 4 · test_deepseek_provider 3
test_company_loop 3 · test_git_workspace_safety 2 · test_backup_agents 2 · test_task_resolve 1
```

---

## 2. Что реально запускалось (точные команды, коды выхода)

Окружение: `Python 3.13.5` (системный `/usr/bin/python3`), pytest **не установлен системно** (`No module named pytest`).
Использован **уже существовавший** venv аудита `audit/.venv` (pytest 9.2.0, fastapi 0.162.0, uvicorn 0.54.0,
python-multipart 0.0.33, pypdf 6.21.4, httpx2 2.16.0). **Новые пакеты не устанавливались**, сеть не использовалась.

### 2.1 Полный pytest-прогон (основной результат)

```bash
cd audit/_work_t4/pkg                    # очищенная копия без __pycache__/egg-info
env -u DEEPSEEK_API_KEY -u OPENROUTER_API_KEY -u ADC_OPENROUTER_ENABLED -u ADC_OPENCODE_ENABLED \
    PYTHONDONTWRITEBYTECODE=1 audit/.venv/bin/python -m pytest -q -p no:cacheprovider --durations=10
```
```
........................................................................ [ 38%]
.......................................................... [ 69%]
..........................................................               [100%]
188 passed, 14 subtests passed in 17.77s
[exit 0]
```
Повторы (стабильность): ещё два прогона → `188 passed, 14 subtests passed in 18.67s` и `… in 15.24s`, оба exit 0.
Прогон из каталога с кириллицей, пробелами и `#` в пути
(`/home/bazil/Документы/…/_work_t4/pkg_spaced`) → **188 passed**, exit 0. Самый долгий тест — 0.91 s
(`test_cli_exit_codes.py::test_spec_generate_without_key_fails_closed_with_actionable_message`), весь набор < 20 s.

**Вывод:** заявление в `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md:5` — «188 автоматических тестов (0 failed)» — **подтверждено**.

### 2.2 Smoke-скрипты

```bash
python audit/.venv/bin/python scripts/smoke_cli.py --help
# SMOKE RESULT=PASS
# PROJECT_ID=b2b-finder; TASKS=7; LEADS=2; QUALIFIED=2; APPROVED_DRAFTS=1
# Assertions: idempotent planning, CSV provenance and dedup, ICP score explanations, human status changes,
#             draft approval, export, SQLite backup/restore.
# External API calls: none. OpenCode invoked: no. Message sender invoked: no.
# [exit 0]

python audit/.venv/bin/python scripts/smoke_gui.py --help
# PASS: live local GUI started and served /, /static/app.js, /api/health, /api/dashboard
# PASS: unconfigured OpenRouter/OpenCode are reported truthfully; no external API was called
# [exit 0]

python audit/.venv/bin/python scripts/test_deepseek_live.py        # без ключа, только офлайн-часть
# [1/2] Локальная проверка всех 4 отделов BAIAS и Общего CEO: УСПЕШНО
#       … Сформировано актов приёмки отделов: 4 / расхождений: 2 / решений на подписи: 6
# [2/2] Сетевой тест DeepSeek API пропущен: ключ DEEPSEEK_API_KEY ещё не задан в .env.
# [exit 0]
```

⚠️ `--help` у smoke-скриптов **не обрабатывается** (нет `argparse`) — они игнорируют любые аргументы и выполняют
полный сценарий. Для smoke это безвредно, но «`--help`» вводит в заблуждение.

### 2.3 CLI

```bash
PYTHONPATH=src python3 -m ai_dev_company.cli --help        # системный python3 3.13.5 → exit 0
PYTHONPATH=src python3 -m ai_dev_company.cli doctor        # без .env/ключа  → exit 1, {"ready": false, …}
python3 -m ai_dev_company.cli --version                    # exit 2: "the following arguments are required: command"
```
Импорт и `--help` работают **на чистом системном Python 3.13 без каких-либо пакетов** (FASTAPI и др. импортируются лениво).

`doctor --no-network` в копии со **штатным `.env`** архива и подменённым ключом (`DEEPSEEK_API_KEY=sk-dummy…`,
чтобы не было сетевого вызова):
```
OK   python_version | 3.13.5 (requires >=3.11)      OK  openrouter_enabled | ADC_OPENROUTER_ENABLED
OK   workspace_writable                             OK  openrouter_key_present | key is configured
OK   ceo_model_route | CEO route configured         OK  opencode_model_configured | openrouter/deepseek-chat
OK   git_cli | /usr/bin/git
FAIL opencode_enabled | ADC_OPENCODE_ENABLED        FAIL docker_cli | docker CLI not found
FAIL opencode_executor_image | executor image or Docker daemon is not ready
SKIP openrouter_api_key_valid / openrouter_api / configured_models / configured_models_priced / opencode_model_tool_support
ready= False                                        [exit 1]
```
`--no-network` корректно превращает live-проверки в `SKIP` и **не** позволяет объявить `ready: true` (код `_doctor`,
`cli.py:209-299`: `ready = all(x["ok"] is True …)`). Это хорошее поведение «fail-closed».

Проверка резолва конфигурации со **штатным `.env`** (dummy-ключ, без сети):
```
provider: deepseek | base_url: https://api.deepseek.com/v1
routes: {"default":["deepseek-chat"],"ceo":["deepseek-reasoner","deepseek-chat"],…} | enabled: True
```
То есть поставляемый `.env` действительно переключает систему в DeepSeek-режим и задаёт маршруты моделей.

### 2.4 Что НЕ запускалось (и почему)

| Не запускалось | Причина |
|---|---|
| `scripts/test_deepseek_live.py` часть [2/2] | требует реальный `DEEPSEEK_API_KEY` → платный вызов |
| `adc setup`, `adc models`, любые `plan-ai/develop/run-task` с моделью | сеть + ключ |
| `docker compose --profile test run tests` | Docker CLI/daemon отсутствуют в среде аудита |
| `pip install -e '.[all]'`, сборка wheel, установка зависимостей | запрет на установку пакетов, отсутствие сети; `setuptools` в venv нет → `pip wheel --no-build-isolation` падает `BackendUnavailable: Cannot import 'setuptools.build_meta'` |
| Измерение покрытия через `coverage` | пакет не установлен и не устанавливался → структурная оценка (§5) |

---

## 3. Упаковка и воспроизводимость установки

`pyproject.toml` присутствует, `setuptools>=68`/`wheel` — build backend, `requires-python = ">=3.11"`.

| Аспект | Факт | Оценка |
|---|---|---|
| Runtime-зависимости | `dependencies = []` (stdlib-only ядро) | ✅ отлично — CLI работает на голом Python |
| Опциональные | `dev = ["pytest>=8.0"]`, `pdf`, `gui = [fastapi>=0.115,<1, uvicorn>=0.30,<1, python-multipart>=0.0.9,<1, pypdf>=5.0,<7]`, `all` | ⚠️ **диапазоны, не пины**: `pytest>=8.0` без верхней границы (проверено на pytest 9.2.0 — ok, но не гарантировано), `fastapi>=0.115,<1` сегодня уже разрешается в 0.162/starlette 1.10 |
| Lock-файл | **нет** (`uv.lock`, `requirements.lock`, `pip-compile` отсутствуют) | ⚠️ разная сборка окружения через месяцы может дать другие версии |
| Минимальный Python | заявлено `>=3.11`; `doctor` проверяет `sys.version_info >= (3, 11)` | ✅ согласованно; проверено на 3.13.5. **3.11/3.12 фактически не прогонялись** (в среде только 3.13) |
| Docker | `python:3.12-slim`, `pip install ".[all]"`, non-root UID 10001 | ✅ зафиксирован образ Python 3.12, ⚠️ внутри контейнера зависимостями **не запинены** |
| Тестовый контейнер | `docker-compose.yml: tests` — `pytest -q`, `read_only`, `tmpfs`, `cap_drop: ALL`, `no-new-privileges` | ✅ хорошая гигиена; не проверено запуском (нет Docker) |
| Запуск без установки | `PYTHONPATH=src python3 -m ai_dev_company.cli --help` работает | ✅ |
| Артефакты сборки в архиве | в исходниках лежат `src/ai_dev_company.egg-info/`, `__pycache__/*.pyc` (cpython-313), `.pytest_cache/`, `scripts/__pycache__` | ⚠️ мусор в дистрибутиве; egg-info отдаёт в `PKG-INFO` версию **0.5.0** (ADC), расходящуюся с именем «BAIAS v1.0» |
| Конфликтная конфигурация | при `DEEPSEEK_API_KEY` задан явно env-переменной `ADC_ROUTER_PROVIDER=deepseek` и `.env` — маршруты DeepSeek; но **при отсутствии `ADC_ROUTER_PROVIDER`** `Settings.from_env` (`config.py:65-66`) уходит в `provider="openrouter"`, если задан `OPENROUTER_API_KEY`, и **игнорирует** маршруты DeepSeek (`model_routes_json="{}"`) | ⚠️ хрупкий дефолт, тестами не зафиксирован (см. §6, риск R3) |
| Документация тестов | README/INSTALL дают `pytest -q`, `python scripts/smoke_cli.py`, `smoke_gui.py` | ✅ команды корректны и воспроизводятся |
| Устаревшие утверждения в доках | `docs/GUI_AUDIT_RU.md:41,73` — «единый полный `pytest` нельзя объявить успешно завершённым»; `docs/STATUS_REPORT_RU.md:52` — «85 passed» (v0.4.2) | ⚠️ противоречит факту (188 passed одним прогоном) — риск для доверия к докам |
| Отчёт о live-тесте | `scripts/test_deepseek_live.py` prints «полностью готовы к работе!» при отсутствии ключа | ⚠️ см. §6 R2 |

---

## 4. Качество самих тестов

**Сильные стороны**
- **Все сетевые вызовы замоканы**: `urllib.request.urlopen` подменяется, DeepSeek/OpenRouter эмулируются
  локальными `http.server`-моками (`tests/test_deepseek_provider.py:_MockDeepSeekServer`), GUI-smoke поднимает
  реальный uvicorn на loopback. Греп `pytest_net_markers.txt` не нашёл ни одного теста, ходящего в интернет.
- **Нет `skip`/`xfail`** — ни одного `pytest.skip`, `skipif`, `xfail` в 19 файлах. Ничего не скрыто за skip.
- **Плотность утверждений высокая**: ~840 assert/self.assert на 4 801 строку; проверяются **exit-коды**
  (`test_cli_exit_codes.py`), **fail-closed при отсутствии ключа**, **бюджетные резервации и их гонки**
  (`test_setup_proxy.py`: атомарный резерв при конкурентных запросах, отсутствие утечки реального ключа в контейнер,
  `--network none`), **безопасность git-worktree**, **redaction ключей в логах**.
- **Property-ish проверки**: идемпотентность планирования, дедупликация CSV, изоляция компаний, HMAC-шифрование ключа.
- Тесты **быстрые** (< 20 s) и **детерминированные** (3 повтора + путь с кириллицей/пробелами).
- Покрыты «новые» BAIAS-модули: `test_baias_core` (20), `test_departments_dev_it` (9), `test_departments_fin_acc` (7),
  `test_quality_and_privacy` (14), `test_company_ceo_and_api` (11), `test_deepseek_provider` (3).

**Слабые стороны**
- **Смешение стилей**: 5 файлов на `unittest.TestCase`, 14 — на «голых» pytest-функциях; нет `conftest.py`
  с общими фикстурами (setup дублируется хелперами `setup(tmp_path)` в каждом файле).
- **Мусорный артефакт**: `tests/test_core.py` — неизменённая копия теста MVP 0.2 (доказано `diff`); 8 тестов дублируют
  покрытие `test_b2b`/`test_budget_router`/`test_git_workspace_safety`. Не вредно, но сигнал «тесты не пересобраны».
- **Нет маркеров** (`pytest.mark.slow/integration/network`), нет `pytest-timeout`, нет ретраев: сетевые тесты
  (`test_setup_proxy`, `test_deepseek_provider`) держат реальные loopback-сокеты и могут быть чувствительны к загруженной машине.
- **Нет проверки синтаксиса JS/CSS** внутри pytest (только `smoke_gui.py` проверяет наличие `function loadDashboard`).
- **Утверждения о «Docker-изоляции»** в тестах проверяют только **построение argv-команд** (`--network none`),
  а не реальный запуск контейнера.

---

## 5. Оценка покрытия (без `coverage`, структурно)

Плагин отсутствует; `pip install -e '.[dev]'` и установка `coverage` запрещены условиями. Использованы три прокси:

**(a) Импортируемость (автотест «дымового импорта»).** Скрипт `_work_t4/probe_imports.py` импортирует все 27 модулей
`src/ai_dev_company/*.py` при доступных опциональных пакетах:
`modules total=27 imported=27 failed=0` — все модули импортируются, скрытых `ImportError` нет.

**(b) Матрица «модуль → сколько тестовых файлов его импортирует/упоминает»** (`module_ref_matrix.txt`):

| Модуль (строк) | Файлов тестов | Комментарий |
|---|---:|---|
| `cli` (810) | 8 | +
| `budget` (175) | 7 | +
| `router` (344) / `openrouter_proxy` (407) / `opencode` (195) / `orchestrator` (535) | 3 | +
| `config` (97) | 3 | + |
| `departments_dev_it` (1859) / `departments_fin_acc` (913) / `company_ceo_and_api` (2302) / `quality_and_privacy` (1316) | 2 | только через «свой» тест-файл |
| `webapp` (1210) | 1 | только `test_gui` |
| `baias_core` (1652) | 1 | только `test_baias_core` |
| `git_workspace`, `recovery`, `agents`, `specs`, `deepseek_direct`, `security`, `planner` | 1 | мало |
| **`omniroute_free` (21)** | **0** | **не тестируется вообще** |

**(c) Оценка покрытия публичного API** (`probe_api_coverage.py` — AST: какие публичные методы классов/функции
встречаются в телах тестов):

| Модуль | Публичных вызываемых | Ссылаются тесты | Доля |
|---|---:|---:|---:|
| `cli` | 1 | 1 | 100 % |
| `departments_fin_acc` | 13 | 10 | 77 % |
| `baias_core` | 52 | 37 | 71 % |
| `departments_dev_it` | 17 | 12 | 71 % |
| `quality_and_privacy` | 22 | 15 | 68 % |
| `orchestrator` | 5 | 3 | 60 % |
| `webapp` | 2 | 1 | 50 % |
| **`company_ceo_and_api`** | **37** | **18** | **49 %** |

Не покрыто (примеры): `CompanyInstanceManager.get_company/resolve_workspace_file/connect_db/validate_company_id`,
`ClientKeyVault.mask_raw_key`, `CompanyTaskQueue.get_task/update_task_status`, `CompanyCEO.check_cross_department_consistency`,
`create_baias_router`, `normalize_mode/normalize_departments/calculate_subscription_quote`;
`QualityController.check_third_party_ready/check_metrics_grounding/pass_internal_qc/accept_by_client`;
`BaiasDatabase.*` (connection/ensure_company/save_decision/get_decision/upsert_fact/…);
`CashGapDetector.build_calendar_and_detect_gaps`, `CityDatabase.seed_samara_pilot`, `TaskOrchestrator.parallel_review`.

Метрика (c) — **консервативная нижняя граница**: непокрытый метод может вызываться косвенно. Тем не менее видно
системный паттерн: **самые крупные модули (`company_ceo_and_api` 2302, `departments_dev_it` 1859, `baias_core` 1652,
`quality_and_privacy` 1316, `webapp` 1210, ≈ 8.2k из 12.3k строк `src`) опираются на 1-2 тестовых файла каждый**,
и публичный API `company_ceo_and_api` покрыт наполовину. Оценка покрытия строк, вероятно, выше (тесты «толстые» —
вызовы через хелперы), но она **нигде не измерялась и не публикуется**.

**Итоговая оценка тестового покрытия: 7.5 / 10.**

Разложить по весам:

| Критерий | Вес | Балл | Обоснование |
|---|---:|---:|---|
| Наличие и проходимость | 30 % | 9.5 / 10 | 188 passed, 4 воспроизведённых прогона, <20 s |
| Детерминизм / изоляция от сети | 20 % | 9.0 / 10 | всё замокано, нет skip, есть локальные серверы |
| Покрытие критичных путей | 25 % | 7.0 / 10 | бюджет/безопасность/exit-коды — отлично; крупные BAIAS-модули — по одному файлу; `omniroute_free` — 0 |
| Покрытие «DeepSeek Edition» специфики | 15 % | 5.0 / 10 | только `test_deepseek_provider.py` (3 теста), GUI-smoke проверяет «not_configured» |
| Инфраструктура тестов (coverage, lock, CI) | 10 % | 3.5 / 10 | нет `coverage`, нет lock, нет CI-конфига, нет `conftest.py` |

---

## 6. Риски «не воспроизводится» (с причинами и весом)

| # | Риск | Причина | Вес | Как снизить |
|---|---|---|---|---|
| **R1** | Окружение соберётся в других версиях | `dependencies = []` хорошо для ядра, но `[gui]`/`[dev]` — **диапазоны, не пины**, lock-файла нет; heute `fastapi 0.162 / starlette 1.10` попадают под `>=0.115,<1` | Средний | зафиксировать `requirements.lock` или `uv.lock`; закрепить верхние границы (`fastapi<0.2`, `starlette<2`, `pytest<10`) |
| **R2** | Ложный сигнал «готово» | `scripts/test_deepseek_live.py` при отсутствии ключа печатает «прямое подключение и ядро BAIAS полностью готовы…» с exit 0; живой API не проверялся | Средний | явно разделять «офлайн ok / live не выполнен», exit ≠ 0 при пропуске live-шага (по флагу) |
| **R3** | DeepSeek-режим не зафиксирован тестами | `Settings.from_env` при наличии `OPENROUTER_API_KEY` и **отсутствии** `ADC_ROUTER_PROVIDER` выбирает `openrouter` и **отбрасывает** DeepSeek-маршруты (`model_routes_json="{}"`); тест `test_settings_from_env_auto_configures_deepseek` проверяет только ветку «ключ DeepSeek, нет OpenRouter» | Средний-высокий для воспроизводимости конфигурации | добавить тесты на приоритет провайдера, `.env`-без-`ADC_ROUTER_PROVIDER`, конфликт двух ключей |
| **R4** | Live-контур (DeepSeek API, OpenCode, Docker) не проверяется автоматически | Docker/OpenCode/ключ отсутствуют; `doctor` честно отдаёт `ready:false`, но «зелёный» прогон pytest создаёт впечатление полной готовности | Средний | помечать CI-джобу `offline` vs `live`; публиковать «live: not verified» в статусе |
| **R5** | Python 3.11/3.12 фактически не прогонялись | заявлено `>=3.11`, реально проверено только 3.13.5 | Низкий-средний | матрица CI 3.11/3.12/3.13 |
| **R6** | Документы противоречат факту | `GUI_AUDIT_RU.md` («единый pytest нельзя объявить успешным»), `STATUS_REPORT_RU.md` («85 passed», v0.4.2) при фактических 188 passed | Низкий (но бьёт по доверию) | перегенерировать метрики в доках из реального прогона |
| **R7** | Мусор в дистрибутиве | `egg-info` (версия 0.5.0), `__pycache__` cpython-313, `.pytest_cache` в архиве | Низкий | `.gitignore`/чистка перед упаковкой; `python -m build` без `egg-info` |
| **R8** | Тесты BAIAS-модулей «свои для себя» | 1 тестовый файл на модуль на 1.3-2.3k строк; возможна подгонка под реализацию | Низкий-средний | измерить `coverage` и добавить negative/fuzz-тесты |

---

## 7. Рекомендации (по приоритету)

1. **Добавить `coverage`** (`pytest-cov`) и порог в CI (например `--cov-fail-under=70`), опубликовать отчёт — сейчас покрытие не измеряется вовсе.
2. **Lock-файл** (`uv lock` / `pip-compile`) для `[all]`, и подтянуть в `Dockerfile`.
3. **Тесты конфигурации DeepSeek**: приоритет провайдера, `.env` без `ADC_ROUTER_PROVIDER`, конфликт ключей, fallback маршрутов — закрывает R3.
4. **Матрица Python 3.11/3.12/3.13** в CI + отдельный `live`-job (ручной, с ключом), маркировать тесты `-m "not live"`.
5. Переписать `test_deepseek_live.py`: чёткий статус `LIVE=SKIPPED` + опциональный `--require-live`.
6. `conftest.py` с общими фикстурами (`tmp settings`, `no-network guard`, авто-`monkeypatch` env) и удалением/помечиванием легаси `tests/test_core.py`.
7. Покрыть `omniroute_free.py` (сейчас 0 ссылок) и публичный API `company_ceo_and_api` (`get_company`, `resolve_workspace_file`, `create_baias_router`, `ClientKeyVault.mask_raw_key`).
8. Обновить устаревшие утверждения в `docs/GUI_AUDIT_RU.md`, `docs/STATUS_REPORT_RU.md`; убрать `egg-info`/`__pycache__`/`.pytest_cache` из архива.

---

## 8. Вывод по задаче

- Тестовая инфраструктура **реально работает и воспроизводима офлайн**: `188 passed, 0 failed`, стабильно на 4 прогонах, включая путь с кириллицей/пробелами и без `__pycache__`.
- Все три smoke-скрипта, доступные без ключей и Docker, — **PASS** (в т.ч. настоящий uvicorn в `smoke_gui.py`).
- CLI импортируется и работает на **голом системном Python 3.13 без сторонних пакетов**; `doctor` корректен и fail-closed.
- Основные дефициты: **покрытие не измеряется**, нет lock-файла, крупные BAIAS-модули опираются на по одному тест-файлу, DeepSeek-специфичная конфигурация слабо зафиксирована, live-контур не проверяем в этой среде, часть документации устарела.
- **Оценка тестового покрытия: 7.5 / 10** (запускаемость 9.5, изоляция от сети 9.0, покрытие критичных путей 7.0, DeepSeek-специфика 5.0, инфраструктура 3.5).

*Ограничение аудита: Docker, реальный DeepSeek API и установка зависимостей недоступны/запрещены в среде; выводы по этим частям основаны на коде, конфигурации и документации.*
