# Аудит тестов и воспроизводимости — BAIAS Startup Platform v1.0 (новая сборка)

*Задача t4. Аудитор: test-auditor. Дата: 2026-11-05. Исходник: `~/Загрузки/BAIAS_Startup_Platform_v1.0.zip` (92 файла, sha256 `43a15ed0…1397b4`), распакован в `audit/startup-platform/baias-platform`.*
*Сырьё с точными командами и выводами: [`audit/_raw/startup-pytest.txt`](_raw/startup-pytest.txt) (749 строк). Предыдущая сборка (DeepSeek Edition) — [`TEST_AUDIT.md`](TEST_AUDIT.md).*

---

## 0. Резюме

| Критерий | Прошлая сборка (DeepSeek Edition) | **Новая сборка** |
|---|---|---|
| Файлов тестов | 19 | **18** (−1: `test_deepseek_provider.py`) |
| Строк тестов | 4 801 | **4 631** (−170) |
| Тестов | 188 passed | **185 passed, 0 failed, 0 skip, exit 0** |
| Субтестов | 14 | **14** |
| Отклонение | — | **ровно −3 = удалённые DeepSeek-тесты; ничего другого не пропало** |
| Длительность полного прогона | 15–18 s | 15–24 s |
| Воспроизведено прогонов | 4 | **7** (из них 4 — в чистом окружении/без PYTHONPATH/по файлам) |
| Smoke-скриптов проходит | 3 из 3 | **2 из 2** (`smoke_cli`, `smoke_gui`; третий удалён) |
| **Оценка тестов** | 7.5 / 10 | **7.0 / 10** |

**Главный вывод: тесты новой сборки полностью зелёные и воспроизводимые. Ничего не сломалось от удаления DeepSeek-подсистемы — ни один тест не падает, ни один импорт не битый. Но качество тестовой инфраструктуры не улучшилось ни по одному пункту: сборка — чистый откат функционала, и вместе с 3 удалёнными тестами исчезла последняя проверка конфигурации провайдера. Оценка снижена 7.5 → 7.0 именно за это, а не за сломанные тесты.**

---

## 1. Инвентарь тестового хозяйства (новая сборка)

| Артефакт | Строк | Запуск |
|---|---:|---|
| `tests/` — **18** файлов `test_*.py` | 4 631 | `pytest -q` (из `pyproject.toml`: `testpaths=["tests"]`, `pythonpath=["src"]`) |
| `scripts/smoke_cli.py` | 84 | `python scripts/smoke_cli.py` |
| `scripts/smoke_gui.py` | 82 | `python scripts/smoke_gui.py` |
| `scripts/opencode_proxy_bridge.py` | 130 | не тестовый (рантайм-бридж) |
| `tests/conftest.py` | — | **по-прежнему отсутствует** |
| `coverage` / `pytest-cov` | — | **по-прежнему не заявлены и не установлены** |
| `.env` / `.env.example` | — | в поставке **нет ни одного** (в прошлой сборке `.env` с ключом лежал в архиве) |

Распределение по файлам (из прогона «по одному файлу», сумма сходится с общим прогоном):

```
test_gui 28 · test_ai_planner 22 · test_baias_core 20 · test_budget_router 16 · test_quality_and_privacy 14
test_setup_proxy 13 · test_company_ceo_and_api 11 · test_b2b 10 · test_departments_dev_it 9 · test_orchestrator 8
test_core 8 · test_cli_exit_codes 7 · test_departments_fin_acc 7 · test_recovery 4 · test_company_loop 3
test_git_workspace_safety 2 · test_backup_agents 2 · test_task_resolve 1
= 185 (+14 subtests в test_company_ceo_and_api)
```

Удалён `tests/test_deepseek_provider.py` (170 строк, 3 теста): проверял `deepseek_direct`-маршрутизатор, proxy с fallback-ценой и авто-конфигурацию `Settings.from_env` для DeepSeek. Удалялся вместе с кодом — легитимно, «висячих» тестов не осталось.

---

## 2. Что реально запускалось — точные команды и коды выхода

Окружение: `Python 3.13.5`, pytest **9.2.0**, venv аудита `audit/.venv` (fastapi, uvicorn, python-multipart, pypdf, reportlab, httpx2). **Сеть не использовалась, пакеты не устанавливались.**

### 2.1 Основной прогон (обязательный контракт задачи)

```bash
cd audit/startup-platform/baias-platform
timeout 600 env -u DEEPSEEK_API_KEY PYTHONPATH=src audit/.venv/bin/python -m pytest -q
```
```
........................................................................ [ 38%]
.......................................................... [ 70%]
.......................................................                  [100%]
185 passed, 14 subtests passed in 24.47s
exit_code: 0
```
**Падений нет → первых 40 строк падений не существует. failed = 0, error = 0, skipped = 0, xfail = 0.**

### 2.2 Контрольные прогоны на воспроизводимость (все exit 0)

| # | Вариант запуска | Результат |
|---|---|---|
| 1 | `pytest -q` **без `PYTHONPATH`** (полагаемся на `pythonpath=["src"]` из `pyproject.toml`), cwd = корень поставки | **185 passed** in 20.15 s |
| 2 | То же, повтор ×2 | **185 passed** in 17.73 s / 16.52 s |
| 3 | **Пустое окружение** `env -i HOME=$HOME PATH=/usr/bin:/bin PYTHONPATH=src … pytest -q` (нет ни одного API-ключа, ни `DEEPSEEK_*`, ни пользовательских переменных) | **185 passed** in 21.17 s |
| 4 | `PYTHONDONTWRITEBYTECODE` не задан, `-p no:cacheprovider` | **185 passed** in 15.47 s |
| 5 | По одному файлу, 18 вызовов `pytest -q tests/test_X.py` | **все exit 0**, сумма = 185 |

Вывод: **результат стабилен и не зависит ни от внешнего окружения, ни от кэша, ни от порядка файлов.** Удаление DeepSeek не внесло нестабильности.

### 2.3 Прогоны, которые **не** удались, и почему это не дефекты сборки

| Проверка | Код | Разбор |
|---|---:|---|
| `pytest -q` из **родительского** каталога (`pytest baias-platform`) | **2** | `import file mismatch` для `test_core`: pytest рекурсивно находит **вторую копию** теста во вложенном `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/tests/test_core.py`. Воспроизведено на **чистой копии без `__pycache__`** → причина не в `.pyc`, а в самой поставке. С `--ignore=baias-platform/original-materials` → **185 passed**. |
| `python -m unittest discover -s tests -t .` | 1 | `Start directory is not importable` — нет `tests/__init__.py`. Это ожидаемо, проект объявляет pytest в `[tool.pytest.ini_options]`. |
| `python -m unittest discover -s tests` | **0** | **Ran 61 tests … OK** — сборка не зависит от единственного раннера. |

Мелочь, но важная для будущих аудиторов: **запускать надо из корня поставки.** Из родителя pytest падает на вложенной копии MVP.

### 2.4 Пункты (а)–(е) контракта

| Пункт | Команда | Код | Результат |
|---|---|---:|---|
| **(а)** Компиляция | `python -m compileall -q src scripts` | **0** | Без выводов об ошибках; 30 файлов `.py` в `src`+`scripts` скомпилированы. Синтаксически чисты. |
| **(б)** CLI | `PYTHONPATH=src python -m ai_dev_company.cli --help` | **0** | 36 подкоманд, 57 строк справки, кодировка UTF-8 корректна. |
| **(в)** Smoke CLI | `python scripts/smoke_cli.py` | **0** | `SMOKE RESULT=PASS`; `PROJECT_ID=b2b-finder; TASKS=7; LEADS=2; QUALIFIED=2; APPROVED_DRAFTS=1`; «External API calls: none. OpenCode invoked: no.» |
| **(г)** Smoke GUI | `python scripts/smoke_gui.py` | **0** | `PASS: live local GUI started and served /, /static/app.js, /api/health, /api/dashboard` + `PASS: unconfigured OpenRouter/OpenCode are reported truthfully; no external API was called` |
| **(д)** Импорты после удаления | см. §3 | **0** | 26/26 подмодулей импортируются; 0 упоминаний `deepseek` во всей сборке |
| **(е)** pyproject | `tomllib`-разбор | **0** | `dependencies = []` — подтверждено (см. §4) |

Дополнительно к контракту:

| Пункт | Команда | Код | Результат |
|---|---|---:|---|
| CLI на **голом** системном Python без venv | `python3 -m ai_dev_company.cli --help` | **0** | Работает — заявленный `dependencies=[]` реален, сторонних пакетов не нужно |
| `doctor` | `python -m ai_dev_company.cli doctor` | **1** | **Корректный fail-closed**: `"ready": false`, `python_version ok`, `workspace_writable ok`, `openrouter_enabled` — нет. Ключей нет — честно. |
| `unittest` (stdlib-раннер) | `python -m unittest discover -s tests` | **0** | 61 test OK |

---

## 3. (д) Удаление `deepseek_direct.py` / `test_deepseek_live.py` — проверка импортов

| Проверка | Результат |
|---|---|
| `src/ai_dev_company/deepseek_direct.py`, `scripts/test_deepseek_live.py`, `tests/test_deepseek_provider.py` | **отсутствуют** (как и задумано) |
| `grep -rniI deepseek` по всей сборке (кроме `original-materials`) | **0 совпадений** — ни импортов, ни строк, ни конфигов, ни документации не осталось |
| Импорт **всех 26** подмодулей `ai_dev_company` (`pkgutil.iter_modules`) | **26 ok / 0 failed** |
| `import ai_dev_company.deepseek_direct` | `ModuleNotFoundError` — ожидаемо, модуля нет |
| Относительные импорты внутри пакета | битых нет (все 26 модулей импортируются, а сборка пакета — рекурсивная) |

**Ничего не сломано.** Заодно подтверждено повторным запуском инструментов `_raw/probe_imports.py` и `_raw/probe_api_coverage.py` из прошлого аудита на новой сборке: было 27 модулей, стало **26** (−`deepseek_direct`), импортируются все.

**Побочный эффект (не поломка, но потеря):** последняя проверка конфигурации провайдера исчезла. `tests/test_deepseek_provider.py::test_settings_from_env_auto_configures_deepseek` был **единственным** тестом, вызывавшим `Settings.from_env` для проверки выбора провайдера. Сейчас:

- `config.py:78` `router_provider=os.getenv("ADC_ROUTER_PROVIDER", "openrouter")` — тестами **не зафиксировано**;
- `router.py:48-52` — три ветки `ValueError` (`ADC_ROUTER_PROVIDER must be 'openrouter' or 'omniroute'`, `ADC_FREE_ONLY requires …`, `OmniRoute integration is restricted to …`) — **0 упоминаний в тестах**, ветки не покрыты;
- `Settings.from_env()` вызывается из тестов **только** в `test_gui.py` (7 раз) ради GUI-потоков, а не выбора провайдера.

Аудиторская проверка «от себя» (не тест проекта): `ADC_ROUTER_PROVIDER=bogus` → `Settings.from_env()` молча возвращает `'bogus'`, и ошибка всплывает только при создании `OpenRouterClient` — `ValueError: ADC_ROUTER_PROVIDER must be 'openrouter' or 'omniroute'`. **Поведение fail-closed правильное, но незастрахованное тестом: регрессию никто не поймает.**

---

## 4. (е) pyproject.toml и зависимости

```toml
requires-python = ">=3.11"
dependencies = []                                   # ✅ stdlib-only ядро
[project.optional-dependencies]
dev = ["pytest>=8.0"]
pdf = ["pypdf>=5.0,<7"]
gui = ["fastapi>=0.115,<1", "uvicorn>=0.30,<1", "python-multipart>=0.0.9,<1", "pypdf>=5.0,<7"]
all = [...те же...]
[tool.pytest.ini_options]
testpaths = ["tests"]; pythonpath = ["src"]
[project.scripts]
adc = "ai_dev_company.cli:main"; adc-gui = "ai_dev_company.webapp:main"
```

| Аспект | Факт | Оценка |
|---|---|---|
| `dependencies = []` | Подтверждено: CLI `--help` работает на голом `python3` без venv | ✅ отлично |
| Сторонние импорты в `src`+`tests`+`scripts` | только `fastapi`, `pydantic`, `pypdf`, `reportlab`, `uvicorn`, `pytest` — все из `[gui]`/`[pdf]`/`[dev]` | ✅ согласовано |
| `pythonpath = ["src"]` | Позволяет `pytest -q` без `PYTHONPATH` — проверено (185 passed) | ✅ |
| Диапазоны, не пины | `pytest>=8.0` без верхней границы; `fastapi>=0.115,<1` | ⚠️ **без изменений с прошлой сборки** |
| Lock-файл | **нет** (`uv.lock`/`requirements*.txt` отсутствуют) | ⚠️ без изменений |
| `reportlab` | импортируется в `tests/test_gui.py`, но **не объявлен ни в одной экстра-группе** | ⚠️ **новое наблюдение**: `pip install -e '.[all]'` в Dockerfile для тестов на чистой базе `python:3.12-slim` оставил бы `test_gui.py` без зависимости |
| Версия пакета | `version = "0.5.0"` (ADC) против имени «BAIAS v1.0» | ⚠️ без изменений |
| Python 3.11/3.12 | заявлено `>=3.11`, реально прогнан только **3.13.5** | ⚠️ без изменений |

`docker-compose.yml` содержит сервис `tests` (profile `test`, `read_only`, `tmpfs`, `cap_drop: ALL`, `no-new-privileges`) с `pytest -q -p no:cacheprovider`. Docker в среде аудита отсутствует — **не проверено запуском** (как и в прошлый раз). `Dockerfile` копирует `tests`, но **не `scripts/`** — `smoke_cli.py`/`smoke_gui.py` внутри контейнера недоступны.

---

## 5. Качество тестов: что сломалось / что починилось

### Починилось
- ✅ **`.env` с секретами исчез из архива** — прошлая находка безопасности закрыта; в тестовом прогоне больше нечего утекать (проверено: `ls .env .env.example` → оба отсутствуют).
- ✅ **Мусора сборки нет** (`__pycache__`, `.pytest_cache`, `egg-info`) — прогон этого не касается, но тестовая гигиена чище.
- ✅ **Удалён `test_deepseek_live.py`** — скрипт-«ложный сигнал», печатавший «полностью готовы к работе!» при отсутствии ключа с exit 0 (риск R2 прошлого аудита). **R2 закрыт удалением.**
- ✅ Полный прогон по-прежнему зелёный **без сети и без ключей**, в том числе при `env -i`.

### Не починилось (побайтно те же файлы, что и в прошлой сборке)
- ❌ `coverage`/`pytest-cov` по-прежнему отсутствуют, покрытие **не измеряется**.
- ❌ `tests/conftest.py` по-прежнему нет — setup дублируется в каждом файле.
- ❌ Нет lock-файла, нет CI-конфига, нет маркеров (`-m slow/integration`), нет `pytest-timeout`.
- ❌ `tests/test_core.py` — по-прежнему легаси-копия из MVP 0.2 (8 тестов дублируют другое покрытие).
- ❌ `omniroute_free.py` — по-прежнему **1 упоминание**, фактически не тестируется.
- ❌ Покрытие публичного API **не изменилось цифра в цифру**: `baias_core` 37/52 (71 %), `quality_and_privacy` 15/22 (68 %), `departments_dev_it` 12/17 (71 %), `departments_fin_acc` 10/13 (77 %), **`company_ceo_and_api` 18/37 (49 %)**, `webapp` 1/2, `orchestrator` 3/5, `cli` 1/1. Крупнейшие модули (2 302, 1 859, 1 652, 1 316, 1 198 строк ≈ 8.3k из 13.1k строк `src`) опираются на **один** тест-файл каждый.
- ❌ Документы противоречат факту (см. §6).

### Новая оценка — почему минус 0.5

| Критерий | Вес | Прошлая | **Новая** | Почему |
|---|---:|---:|---:|---|
| Наличие и проходимость | 30 % | 9.5 | **9.5** | 185 passed, 7 воспроизведённых прогонов, < 25 s, 0 skip |
| Детерминизм / изоляция от сети | 20 % | 9.0 | **9.0** | всё замокано (`urlopen` подменяется, локальные `ThreadingHTTPServer`, `TestClient` in-process), нет skip/xfail |
| Покрытие критичных путей | 25 % | 7.0 | **6.5** | ⬇ минус тест `Settings.from_env` для провайдера; ветки `router.py:48-52` не покрыты; остальное без изменений |
| Специфика текущей конфигурации (маршрутизация openrouter/omniroute) | 15 % | 5.0 (DeepSeek) | **4.0** | ⬇ единственный провайдер-специфичный тест-файл удалён; 4 из 7 изменённых файлов (`config`, `router`, `openrouter_proxy`, `webapp`) не получили ни одного нового теста на изменённые строки |
| Инфраструктура тестов (coverage, lock, CI, conftest) | 10 % | 3.5 | **3.5** | без изменений |

**Итоговая оценка тестов новой сборки: 7.0 / 10** (прошлая — 7.5 / 10).

> Обоснование снижения прямо и честно: код качественно **не сломан** — тестов не стало меньше в смысле падений, прогон репроизводим и детерминирован. Снижение ровно на потерю **последней проверки конфигурации провайдера** и отсутствие измеримого покрытия. По запускаемости и зелёности сборка полностью соответствует прошлой.

---

## 6. Документация внутри поставки противоречит факту (тест-значимое)

| Файл | Строки | Утверждение | Факт |
|---|---|---|---|
| `docs/GUI_AUDIT_RU.md` | 41, 73 | «единый полный `pytest` **нельзя** объявить успешно завершённым» из-за зависаний дочернего CLI | **185 passed одним вызовом, 7 раз подряд, 15–24 s.** Утверждение прямо ложное в текущей сборке |
| `docs/GUI_AUDIT_RU.md` | 49, 57 | «112 тестов прошли в завершившихся групповых запусках» | 185 |
| `docs/GUI_AUDIT_RU.md` | 43-47, 73 | `test_gui.py` 26 passed, `test_orchestrator.py` 5 passed | **28** и **8** |
| `README.md` | 10 | «Unit-тесты и mocked end-to-end тесты проходят» | ✅ правда |
| `README.md` | 38, 40, 147-150 | инструкции `pytest -q`, `smoke_cli.py` | ✅ команды корректны и воспроизведены |

⚠️ **Утверждения о «112 тестах» и о невозможности единого прогона остались и в новой сборке** (файл побайтно идентичен прошлой сборке). При том что заявление «188 тестов» ушло вместе с удалённой `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md`, свежей замены нет нигде — **ни один документ новой сборки не называет актуальное число тестов (185)**.

---

## 7. Пункт R3 прошлого аудита — частично закрыт де-факто, не закрыт тестами

Прошлый аудит подозревал «хрупкий дефолт»: при наличии `OPENROUTER_API_KEY` без `ADC_ROUTER_PROVIDER` терялись DeepSeek-маршруты. После отката DeepSeek ветки, создававшей проблему, больше нет (`config.py` 97 → 82 строки, провайдер-специфичной логики в `from_env` не осталось). **Риск исчез вместе с кодом, но проверки выбора провайдера в тестах по-прежнему нет** — регрессия при будущей работе будет невидима.

---

## 8. Рекомендации (по приоритету)

1. **Добавить тесты на `Settings.from_env` + `OpenRouterClient.__init__`** для `ADC_ROUTER_PROVIDER` ∈ {`openrouter`, `omniroute`, пустой, невалидный}, `ADC_FREE_ONLY` без `omniroute`, невалидный `ADC_MODEL_ROUTES_JSON` — закрывает три непокрытые ветки `router.py:48-52` и восстанавливает то, что удалилось вместе с DeepSeek-тестами.
2. **Обновить `docs/GUI_AUDIT_RU.md`** (§6): убрать ложное «единый pytest нельзя объявить успешным», указать 185 passed; вписать актуальное число тестов в README.
3. **Ввести `coverage` + порог** (`--cov-fail-under=70`) и опубликовать отчёт — сейчас покрытие не измеряется вовсе.
4. **Добавить `reportlab`** в `[dev]`/`[all]` (используется в `tests/test_gui.py`, но не объявлен) и `scripts/` в `COPY` Dockerfile, если smoke-скрипты нужны в контейнере.
5. **Lock-файл** (`uv lock`/`pip-compile`) и пин `pytest<10`, `fastapi<0.2`.
6. **Вынести `original-materials/` из склонируемого тестового дерева** или добавить `norecursedirs` — иначе `pytest` из родительского каталога падает с `import mismatch`.
7. `conftest.py` с общими фикстурами; помечать/удалять легаси `tests/test_core.py`; покрыть `omniroute_free.py` и публичный API `company_ceo_and_api` (49 %).
8. Матрица CI Python 3.11/3.12/3.13.

---

## 9. Вывод по задаче

- **Тесты реально проходят: 185 passed, 14 subtests, 0 failed, 0 skipped, exit 0 — воспроизведено 7 раз**, включая пустое окружение (`env -i`), прогон без `PYTHONPATH` и прогон по файлам. Отклонение от прошлых 188 — **ровно 3 удалённых DeepSeek-теста**.
- **Удаление `deepseek_direct.py` / `test_deepseek_live.py` ничего не сломало**: 26/26 модулей импортируются, 0 упоминаний `deepseek`, компиляция и оба smoke-скрипта — exit 0.
- **`pyproject.toml`: `dependencies = []` подтверждено практикой** — CLI работает на голом системном Python 3.13 без venv.
- Все пункты (а)–(е) контракта выполнены, коды выхода 0 (кроме осмысленного fail-closed `doctor` = 1 и двух неподдерживаемых вариантов запуска, разобранных в §2.3).
- **Оценка тестов: 7.0 / 10** (было 7.5): зелёность и детерминизм сохранены полностью, но удалена последняя проверка конфигурации провайдера, покрытие по-прежнему не измеряется, а `docs/GUI_AUDIT_RU.md` продолжает утверждать, что единый прогон невозможен.

*Ограничение аудита: Docker, реальный OpenRouter/OpenCode и установка пакетов недоступны в среде; вывод по `docker compose --profile test` основан на конфигурации, а не на запуске. Python-версии 3.11/3.12 не прогонялись (в среде только 3.13.5). Все прогоны выполнены с `-u DEEPSEEK_API_KEY`; сеть не использовалась, пакеты не устанавливались. Дерево поставки после аудита возвращено к исходным 92 файлам (лишние `.pyc`/`workspace`/`.adc-data` удалены).*
