# A3. Аудит тестов и воспроизводимости — BAIAS_FULL_ALL_IN_ONE_2026-11-05

**Аудитор:** test-auditor (команда `baias-full-audit`)
**Дата:** 6 ноября 2026
**Объект:** `BAIAS_FULL_ALL_IN_ONE_2026-11-05.zip`, sha256 `12c2bc2414a34b55e6da2aa0d6f67a1af053e2e1532aac6ce1a28f6fc04be676`
**Изолированная копия:** `audit/_work/BAIAS_FULL_ALL_IN_ONE_2026-11-05/` (исходники в `source_full/` не изменялись)
**Сырые логи:** `audit/03_tests/_raw/*.log` — 26 файлов, точные команды и вывод.

> **Сетевые вызовы к DeepSeek/OpenRouter не выполнялись.** Все прогоны — с `env -u DEEPSEEK_API_KEY -u OPENROUTER_API_KEY`.
> Docker и `opencode` в системе отсутствуют, поэтому `docker compose run tests` не проверялся.

---

## 0. Вердикт

| Заявление `00_AGENT_OVERVIEW_AND_STATUS.md` | Факт | Вердикт |
| :--- | :--- | :--- |
| «Статус автотестов: **`188 passed, 0 failed`**» | **2 failed, 186 passed** (стабильно, 3 из 3 повторов) | ❌ **ЛОЖЬ** |
| «`pytest`» воспроизводится по инструкции | Из `pip install -e ".[gui,dev]"` **сбор тестов падает** (exit 2) | ❌ **Невоспроизводимо** |
| `smoke_cli.py PASS` | PASS, exit 0 | ✅ Подтверждено |
| `smoke_gui.py PASS` | PASS, exit 0 | ✅ Подтверждено (но проверяет мало) |
| `test_deepseek_live.py PASS` | **Сетевой тест был ПРОПУЩЕН**, скрипт вернул 0 | ⚠️ **Вводит в заблуждение** |
| «20/14/7/9/11/3 тестов» по модулям | 20/14/7/9/11/3 | ✅ Совпадает точно |
| Покрытие (coverage) | **75 %**, `cli.py` — **27 %** | ⚠️ Не заявлено, но важно |

**Оценка A3: 3,0 / 10.** Тесты технически зрелые и быстрые (188 тестов за ~18 с), но **главное заявление сборки о зелёном статусе неверно**, сборка из артефакта не воспроизводится, а три из четырёх ключевых «доказательств работоспособности» (188 passed, GUI-вкладка, «live» тест) — ложно-зелёные.

---

## 1. Фактический прогон pytest

### 1.1 Окружение

Системный Python **3.13.5** — **без `pytest` и без `fastapi`**:

```
$ python3 -V
Python 3.13.5
$ python3 -c 'import pytest'
ModuleNotFoundError: No module named 'pytest'
$ python3 -c 'import fastapi'
ModuleNotFoundError: No module named 'fastapi'
```

Создан отдельный venv (лог `00_install.log`):

```bash
python3 -m venv audit/.venv-test
audit/.venv-test/bin/pip install -U pip
audit/.venv-test/bin/pip install "pytest>=8.0" "pytest-subtests>=0.13" "pytest-cov>=5" \
    "fastapi>=0.115,<1" "uvicorn>=0.30,<1" "python-multipart>=0.0.9,<1" "pypdf>=5.0,<7"
# ОБЯЗАТЕЛЬНО, иначе сбор тестов падает (см. §2):
audit/.venv-test/bin/pip install httpx2 reportlab
```

### 1.2 Команда прогона

```bash
cd audit/_work/BAIAS_FULL_ALL_IN_ONE_2026-11-05/Version_2_DeepSeek_Direct_Edition
env -u DEEPSEEK_API_KEY -u OPENROUTER_API_KEY \
  /path/to/audit/.venv-test/bin/python -m pytest -q -p no:cacheprovider
```

### 1.3 Результат — 3 повтора (лог `01_pytest_repeat_V2.log`)

| Повтор | Собрано | Passed | Failed | Subtests | pytest time | Wall | Exit |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 188 | 186 | **2** | 14 | 19,46 с | 20,9 с | **1** |
| 2 | 188 | 186 | **2** | 14 | 21,63 с | 23,8 с | **1** |
| 3 | 188 | 186 | **2** | 14 | 17,44 с | 19,0 с | **1** |

**Флаков нет.** Все три прогона дали идентичный набор падений — это детерминированная регрессия, а не нестабильность.

### 1.4 Падающие тесты

```
FAILED tests/test_gui.py::test_settings_expose_existing_role_routes_without_flattening_them
FAILED tests/test_gui.py::test_settings_save_role_routes_separately_from_opencode_model
```

```
tests/test_gui.py:229: AssertionError
E       assert 422 == 200
E       AssertionError: {"detail":"Проверка ключа не прошла: DeepSeek /models response did not expose deepseek-chat or deepseek-reasoner"}
E        +  where 422 = <Response [422 Unprocessable Content]>.status_code
```

### 1.5 Контрольный эксперимент: прошлая сборка (лог `02_pytest_control_prior_build.log`)

Тот же venv, тот же Python, неизменённая прошлая сборка `source_prior/BAIAS_v1.0_DeepSeek_Edition` (sha `44af61a5…`), скопированная в `audit/_work/_control/`:

```
===== CONTROL RUN 1 =====  188 passed, 14 subtests passed in 17.74s  [exit 0]
===== CONTROL RUN 2 =====  188 passed, 14 subtests passed in 18.47s  [exit 0]
```

**Вывод:** «188 passed, 0 failed» — это статус **предыдущей** сборки. Текст в `00_AGENT_OVERVIEW_AND_STATUS.md` не обновлён (или скопирован вручную). Падение привнесено новой сборкой.

### 1.6 Корневая причина регрессии

`src/ai_dev_company/config.py:64` — единственная значимая правка конфигурации в этой сборке:

```python
# было (прошлая сборка):
provider = "deepseek" if (deepseek_key and not openrouter_key) else "openrouter"
# стало (эта сборка):
provider = "deepseek"
```

Строкой ниже:
```python
api_key = (deepseek_key or openrouter_key) if provider == "deepseek" else (openrouter_key or deepseek_key)
```

Тесты `test_gui.py` выставляют **только** `OPENROUTER_API_KEY` через `monkeypatch.setenv` и не задают `ADC_ROUTER_PROVIDER`. Часть набора тестов дополнительно подменяет `urllib.request.urlopen` на фейк, отвечающий в формате OpenRouter (`/key`, каталог моделей). Теперь же, из-за жёсткого `"deepseek"`:

1. провайдер = `deepseek` → `api_key` = OpenRouter-ключ теста;
2. валидация идёт через DeepSeek `/models`;
3. `urlopen` подменён, но проверка не находит `deepseek-chat`/`deepseek-reasoner` в фейковом каталоге OpenRouter;
4. → `422` вместо `200`.

Это **регрессия обратной совместимости, видимая пользователю**: пользователь с одним `OPENROUTER_API_KEY` и без явного `ADC_ROUTER_PROVIDER` теперь молча получает провайдера `deepseek` и нерабочую конфигурацию. То есть дефект не только в тестах — тесты его **поймали**, а сводный документ этого не признал.

> Примечание о формулировке: `00_scope.md` капитана называет это «тесты надеются получить `openrouter`». Точнее — тесты получают `deepseek` и проверяют его валидацию против фейка в формате OpenRouter. Классификация «регрессия обратной совместимости» верна и по существу не зависит от этой нюансировки.

---

## 2. Воспроизводимость из артефакта: **документированная установка не работает**

Инструкция `01_ИНСТРУКЦИЯ_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md:44-62` предписывает:

```bash
pip install -e ".[gui,dev]"
...
pytest
python scripts/smoke_cli.py
python scripts/smoke_gui.py
```

Выполнено дословно в чистом venv (`audit/.venv-documented`, лог `25_documented_install.log`).

### Лестница отказов

| Шаг | Команда | Результат |
| :--- | :--- | :--- |
| 1 | `pip install -e ".[gui,dev]"` | exit 0 (успех) |
| 2 | `pytest` | **exit 2** — `Interrupted: 2 errors during collection` |
| 3 | `pip install httpx2 reportlab` | — |
| 4 | `pytest` | **exit 1** — `2 failed, 186 passed` |

Ошибка шага 2:

```
tests/test_company_ceo_and_api.py:12: in <module>
    from fastapi.testclient import TestClient
E   RuntimeError: The starlette.testclient module requires the httpx2 package to be installed.
tests/test_gui.py:10: in <module>
    from reportlab.pdfgen import canvas
E   ModuleNotFoundError: No module named 'reportlab'
!!!! Interrupted: 2 errors during collection !!!!
============================== 2 errors in 0.59s ===============================
[pytest exit 2]
```

### Необъявленные зависимости, нужные тестам

Полный AST-скан импортов `tests/`, `src/`, `scripts/` дал ровно два сторонних пакета, которых нет в манифесте:

| Пакет | Кто требует | Объявлен в `pyproject.toml`? |
| :--- | :--- | :--- |
| `httpx2` (HTTP-клиент) | `fastapi.testclient` → `starlette.testclient` | ❌ (также отсутствует `httpx`/`httpx2` в любой extras) |
| `reportlab` | `tests/test_gui.py:10` (генерация PDF в тесте) | ❌ |

Манифест:

```toml
dependencies = []
dev = ["pytest>=8.0"]
gui = ["fastapi>=0.115,<1", "uvicorn>=0.30,<1", "python-multipart>=0.0.9,<1", "pypdf>=5.0,<7"]
all = ["pytest>=8.0", "fastapi>=0.115,<1", "uvicorn>=0.30,<1",
       "python-multipart>=0.0.9,<1", "pypdf>=5.0,<7"]
```

Даже extras `all` **не ставит тесты в рабочее состояние**. Причина, по которой автор видел «188 passed»: в его локальном venv `httpx/httpx2` и `reportlab` оказались установлены транзитивно/раньше. **Из артефакта как есть заявленная цифра не воспроизводится ни при каких условиях.**

### Lock-файл и CI

- Lock-файла нет (`*lock*`, `requirements*.txt` — 0 совпадений).
- CI-конфигурации нет (`.github/`, `.gitlab-ci.yml`, `Jenkinsfile`, `Makefile`, `tox.ini`, `noxfile.py` — 0 совпадений).
- `conftest.py` отсутствует: фикстуры дублируются по файлам.
- Единственный намёк на автотесты — сервис `tests:` в `docker-compose.yml:27-48` (`entrypoint: ["pytest"]`, `profiles: ["test"]`). Он унаследует тот же дефект манифеста; проверить нельзя — Docker в системе нет.

Лог: `12_ci_lock_hygiene.log`.

---

## 3. Сверка счётчиков тестов из `00_AGENT_OVERVIEW_AND_STATUS.md`

Лог `03_collect_counts.log`, `pytest -q --collect-only`:

| Модуль | Заявлено в 00_AGENT_OVERVIEW | Фактически собрано | Совпадает |
| :--- | ---: | ---: | :---: |
| `baias_core.py` → `test_baias_core.py` | 20 | **20** | ✅ |
| `quality_and_privacy.py` → `test_quality_and_privacy.py` | 14 | **14** | ✅ |
| `departments_fin_acc.py` → `test_departments_fin_acc.py` | 7 | **7** | ✅ |
| `departments_dev_it.py` → `test_departments_dev_it.py` | 9 | **9** | ✅ |
| `company_ceo_and_api.py` → `test_company_ceo_and_api.py` | 11 | **11** | ✅ |
| `deepseek_provider.py` → `test_deepseek_provider.py` | 3 | **3** | ✅ |
| **Итого по таблице** | 64 + «124 базовых теста ADC» | 64 | ✅ (64 + 124 = 188) |

**Все шесть счётчиков точны.** Таблица модулей в документе — честная. Проблема не в счётчиках, а в **статусе**.

Полная разбивка по файлам (188 тестов):

```
28 test_gui.py          16 test_budget_router.py     9 test_departments_dev_it.py   4 test_recovery.py
22 test_ai_planner.py   14 test_quality_and_privacy.py 8 test_orchestrator.py        3 test_deepseek_provider.py
20 test_baias_core.py   13 test_setup_proxy.py       8 test_core.py                  3 test_company_loop.py
                        11 test_company_ceo_and_api.py 7 test_departments_fin_acc.py  2 test_git_workspace_safety.py
                        10 test_b2b.py              7 test_cli_exit_codes.py         2 test_backup_agents.py
                                                     1 test_task_resolve.py
```

---

## 4. Smoke-скрипты и live-тест

Все три скрипта прогнаны из корня издания V2 с `env -u DEEPSEEK_API_KEY -u OPENROUTER_API_KEY`.

### 4.1 `smoke_cli.py` — ✅ PASS (лог `05_smoke_cli.log`)

```
$ python scripts/smoke_cli.py
SMOKE RESULT=PASS
PROJECT_ID=b2b-finder; TASKS=7; LEADS=2; QUALIFIED=2; APPROVED_DRAFTS=1
Assertions: idempotent planning, CSV provenance and dedup, ICP score explanations,
            human status changes, draft approval, export, SQLite backup/restore.
External API calls: none. OpenCode invoked: no. Message sender invoked: no.
[smoke_cli exit=0] [elapsed_ms=4976]
```

**Действительно содержательный:** реальные подпроцессы CLI, идемпотентность планирования, дедупликация CSV, backup/restore SQLite. Заявление подтверждено.

### 4.2 `smoke_gui.py` — ✅ PASS, но проверяет мало (лог `06_smoke_gui.log`)

```
$ python scripts/smoke_gui.py
PASS: live local GUI started and served /, /static/app.js, /api/health, /api/dashboard
PASS: unconfigured OpenRouter/OpenCode are reported truthfully; no external API was called
[smoke_gui exit=0] [elapsed_ms=1905]
```

Сервер поднимается по-настоящему, маршруты отвечают. Но проверки JS тривиальны: `assert "function loadDashboard" in js`. **Именно поэтому smoke_gui не ловит мёртвую вкладку `loadBaiasView`** — см. §6.1.

### 4.3 `test_deepseek_live.py` — ⚠️ «PASS» без проверки сети (лог `07_live_offline.log`)

```
[1/2] Локальная проверка всех 4 отделов BAIAS и Общего CEO: УСПЕШНО
      - Сформировано актов приёмки отделов: 4
      - Выявлено межотдельческих расхождений (CEO арбитраж): 2
      - Решений, ожидающих подписи клиента: 6

[2/2] Сетевой тест DeepSeek API пропущен: ключ DEEPSEEK_API_KEY ещё не задан в .env.
[test_deepseek_live exit=0] [elapsed_ms=932]
```

**Ключевое:** скрипт печатает «пропущен» и всё равно возвращает **exit 0**. В `00_AGENT_OVERVIEW` это засчитано как «`test_deepseek_live.py PASS`». То есть документ засчитывает как пройденную проверку, которая **не выполнялась**. Живой контур LLM не проверен — ни в этом аудите, ни, судя по всему, в авторском.

### 4.4 Дополнительно: проверка поддельного ключа.

Не относится напрямую к A3, но важно для «воспроизводимости статусов»: в `.env` издания V2 поставляется плейсхолдер
`DEEPSEEK_API_KEY=sk-ВСТАВЬТЕ_ВАШ_КЛЮЧ_DEEPSEEK_СЮДА`, и он **непустой** (`08_env_placeholder_diagnosis.log`, `10_shipped_env_diag.log`):

```
openrouter_api_key repr: 'sk-ВСТАВЬТЕ_ВАШ_КЛЮЧ_DEEPSEEK_'
starts with placeholder guard: True
```

`Settings.openrouter_enabled` при этом = `True` (`ADC_OPENROUTER_ENABLED=true` в `.env`). Защита от плейсхолдера есть только в `test_deepseek_live.py:62` (`startswith("sk-ВСТАВЬТЕ")`); в `router.py:_request` такой проверки нет — там только `if not self.api_key`. Ограничиваюсь констатацией; детальную оценку риска оставляю security-auditor.

---

## 5. Покрытие (coverage)

```
$ python -m pytest -q -p no:cacheprovider --cov=ai_dev_company --cov-report=term-missing
TOTAL   6679 stmts   1663 miss   75%
```

Лог `04_coverage.log`. По крупным модулям:

| Модуль | Строк | Покрытие | Блок оценки |
| :--- | ---: | ---: | :--- |
| `cli.py` | 677 | **27 %** | 🔴 фактически не тестируется |
| `webapp.py` | 950 | **58 %** | 🔴 GUI/API-слой тестируется частично |
| `orchestrator.py` | 365 | **68 %** | 🟠 |
| `openrouter_proxy.py` | 338 | **69 %** | 🟠 |
| `opencode.py` | 118 | 76 % | 🟠 |
| `leads.py` | 290 | 77 % | 🟠 |
| `git_workspace.py` | 123 | 79 % | 🟠 |
| `router.py` | 262 | 79 % | 🟠 |
| `company_ceo_and_api.py` | 815 | 87 % | ✅ (но см. §6.2 — покрытие ≠ корректность) |
| `baias_core.py` | 534 | **90 %** | ✅ |
| `quality_and_privacy.py` | 618 | 87 % | ✅ |
| `departments_dev_it.py` | 545 | **94 %** | ✅ |
| `departments_fin_acc.py` | 382 | **94 %** | ✅ |

**Ключевой вывод:** модули-«витрины» BAIAS (`departments_*`, `baias_core`, `quality_and_privacy`) имеют 87–94 % покрытия — они действительно проверены как **библиотеки**. А два слоя, где живёт интеграция — `webapp.py` (58 %) и `cli.py` (27 %) — покрыты хуже всего. Это ровно то место, где проходит граница «отдел подключён/не подключён» (см. §6), и именно там тесты слепы.

Coverage в проекте **не настроен**: нет `--cov` в конфигурации, нет порога, нет `.coveragerc`. Цифры 75 % удалось получить только доустановив `pytest-cov`.

---

## 6. Ложно-зелёные тесты — главный раздел

Определение, по которому я работал: **тест зелёный, но пользовательское поведение сломано.** Ниже четыре независимых доказательства.

### 6.1 🔴 `loadBaiasView` — вкладка «Платформа BAIAS» мертва, ни один тест этого не видит

**Статическое доказательство** (лог `17_false_green_loadbaiasview_static.log`):

```
$ grep -rn loadBaiasView src/ tests/
src/ai_dev_company/web/app.js:80:  if (view === 'baias') loadBaiasView();

--- функции, определённые в app.js:  loadDashboard loadModels loadProjectDetail loadProjects loadSettings
--- функции load*(), вызываемые в nav():  loadBaiasView() loadDashboard() loadProjects() loadSettings()
--- элементов id="baias-*" в index.html: 33
--- find "baias-" в app.js: 0 обработчиков
```

`nav()` вызывает четыре `load*`-функции; три из них определены, `loadBaiasView` — **нет**. `index.html` объявляет 33 элемента `baias-*` и сам контейнер `id="view-baias"` (строка 57) с пунктом навигации `data-nav="baias"` (строка 21).

**Динамическое доказательство** (лог `18_false_green_loadbaiasview_dynamic.log`). `app.js` исполнен в `vm`-контексте Node 22 с минимальной DOM-заглушкой, затем вызван `nav()` для разных вкладок — ровно то, что делает клик по меню:

```
app.js executed. typeof loadBaiasView = undefined
nav("baias")    -> THREW ReferenceError: loadBaiasView is not defined
nav("projects") -> returned ok
nav("settings") -> returned ok
```

Вкладка «Платформа BAIAS» падает с `ReferenceError` при **каждом** открытии; остальные вкладки работают.

**Почему тесты молчат:**
- `grep` по `tests/` для `loadBaiasView`, `view-baias`, `baias-`, «Платформа BAIAS» — **0 совпадений**;
- `test_gui.py:60-63` проверяет только `GET /static/app.js == 200` — что файл **отдаётся**, а не что он **согласован с разметкой**;
- `smoke_gui.py` проверяет `"function loadDashboard" in js` — тоже не ловит.

Итог: 188 тестов + 2 smoke-скрипта зелёные при полностью нерабочей новой фиче. **Это прямая иллюстрация того, что «зелёный pytest» здесь ничего не гарантирует про продукт.**

### 6.2 🔴 `company_ceo_and_api` vs `departments_*` — тесты подтверждают заглушки

Тесты `test_company_ceo_and_api.py::test_single_and_joint_department_tasks_que01_core04` зелёные. Внутри:

```python
coordinated = self.ceo.coordinate_task("acme_tech", t_joint["task_id"])
self.assertEqual(coordinated["task"]["status"], "COMPLETED")
self.assertIn("development", coordinated["contributions"])
self.assertIn("it", coordinated["contributions"])
self.assertIn("finance", coordinated["contributions"])
```

А `CompanyCEO.coordinate_task` (`company_ceo_and_api.py:1310-1325`) — заглушка, формирующая строки литералами:

```python
contributions: dict[str, str] = {
    lead: f"Lead department '{lead}' prepared primary deliverable for '{task['title']}'."
}
for part in participants:
    contributions[part] = f"Participant department '{part}' verified constraints and co-signed section."
```

**Runtime-доказательство** (лог `16_false_green_ceo_contributions.log`) — реальный вызов на задаче «Согласовать миграцию БД… оценить бюджет, SLA и даунтайм»:

```
status: COMPLETED
contributions:
  'development': "Lead department 'development' prepared primary deliverable for 'Миграция кластера БД'."
  'it':          "Participant department 'it' verified constraints and co-signed section."
  'finance':     "Participant department 'finance' verified constraints and co-signed section."

=> Ни бюджета, ни SLA, ни оценки даунтайма нигде не посчитано.
```

**Модули отделов не подключены вообще.** AST-скан `src/` (лог `13_wiring_departments.log`):

```
--- импортирует ли какой-либо модуль src/ departments_fin_acc / departments_dev_it
import sites: NONE
```

`company_ceo_and_api.py` импортирует только `fastapi` и `pydantic` — **ни одного модуля отделов**. Runtime (`14_ceo_departments_runtime.log`):

```
ai_dev_company.departments_fin_acc: in sys.modules = False
ai_dev_company.departments_dev_it:  in sys.modules = False
signature: (self, company_id: str, task_id: str) -> dict[str, Any]
-> только (company_id, task_id); НЕТ объекта отдела, НЕТ router/LLM, НЕТ данных выписки
```

Единственный мост из ADC в платформу — `webapp.py:474-476`, и он подключает только `create_baias_router`.

**Вывод:** ✅ тезис задачи подтверждён — 87 % покрытия `company_ceo_and_api.py` и 94 % покрытия `departments_*` сосуществуют с тем, что отделы **не вызываются продовым путём**. Тесты подтверждают, что заглушка возвращает строки; они не проверяют, что отдел реально отработал. Это тесты «на форму ответа», а не на функциональность.

### 6.3 🔴 Новый код сборки (`+30` строк) — **не покрыт тестами и падает на 500**

`00_scope.md` фиксирует добавление `list_companies()` и двух маршрутов. Проверка на **реальном** приложении (лог `22_baias_route_matrix.log`, `23_500_root_causes.log`):

```
GET  /api/baias/modes              -> HTTP 200  {"modes":[{"code":"A",...
GET  /api/baias/companies          -> HTTP 500  Internal Server Error
POST /api/baias/tools/privacy-scrub -> HTTP 500  Internal Server Error
```

Причины (разные!):

```
GET /api/baias/companies
  -> AttributeError: 'CompanyInstanceManager' object has no attribute 'instances_root'

POST /api/baias/tools/privacy-scrub
  -> AttributeError: 'tuple' object has no attribute 'scrubbed_text'
```

- `list_companies()` (`company_ceo_and_api.py:518,520`) использует `self.instances_root`, а атрибут называется `instances_dir` (`:263`).
- Эндпоинт `privacy_scrub_endpoint` (`:2159-2164`) обращается к `result.scrubbed_text` / `result.token_map`, но `PIIScrubber.scrub()` возвращает **кортеж** `(text, mapping)` (`quality_and_privacy.py:91`); объект с нужными полями даёт `scrub_with_result`.

**Тесты этого не видят**, потому что ни один тест не вызывает ни `list_companies`, ни `privacy-scrub` (`21_list_companies_untested.log`: `grep` — 0 совпадений). Оба — новые в этой сборке. То есть **новый функционал релиза не покрыт ни одним тестом и не работает**.

### 6.4 🟠 Smoke/live-скрипты не проверяют то, о чём заявляет документ

- `test_deepseek_live.py` → exit 0 при **пропущенном** сетевом тесте (§4.3). Документ трактует это как PASS.
- `smoke_gui.py` → проверяет наличие строки в JS, а не связность разметки и JS (§4.2, §6.1).

---

## 7. Качество тестов в целом (не только ложные зелёные)

### 7.1 Что сделано хорошо

- **Моки аккуратные и локальные**, не подменяют продовый путь целиком: 108 строк `mock/patch` на 4 801 строку тестов (~2 %), при 864 assert.
- **Реальные серверы поднимаются**: `test_setup_proxy.py`, `test_deepseek_provider.py` используют `ThreadingHTTPServer`/сокеты — то есть проверяется настоящий HTTP, а не только фейк `urlopen`.
- Сеть подменяется в 3 файлах из 19 (`test_budget_router.py`, `test_gui.py`, `test_setup_proxy.py`) — 27 строк `urlopen` на весь набор.
- **Изоляция компаний проверяется по-настоящему** (`test_company_ceo_and_api.py:51-91`): разные `db_path`, `workspace_dir`, отсутствие утечки фактов/ключей между компаниями, `assertNotIn` сырого ключа в байтах БД (:179). Это качественные тесты.
- Набор быстрый (~18 с) и детерминированный (0 флаков на 3 повторах).

Лог `19_mock_density.log` — полная таблица по файлам.

### 7.2 Что плохо

- 121 `ResourceWarning: unclosed database in sqlite3.Connection` (`24_warnings.log`) — соединения не закрываются; маскирует утечки и шумит в выводе.
- Нет `conftest.py`, нет фикстур общего уровня, нет маркеров (`slow`/`network`); Setup/teardown дублируется.
- Нет coverage-конфигурации и порога.
- Нет тестов на JS вообще (при том, что GUI — основной способ использования).
- Нет ни одного теста, связывающего `departments_*` с продовым путём — вся интеграция платформы не проверена.

---

## 8. Воспроизводимость из пути с кириллицей и пробелами

Лог `11_pytest_cyrillic_spaces.log`. Копия в `"/tmp/Аудит BAIAS тест путь/a b c/Version_2_DeepSeek_Direct_Edition"`:

```
$ python -m pytest -q -p no:cacheprovider      # (путь с кириллицей и пробелами)
2 failed, 186 passed, 14 subtests passed in 15.29s
[exit 1]
```

**Идентичный результат** с обычным ASCII-путём: те же 2 падения, то же число прошедших. ✅ Путь с кириллицей и пробелами **не** ломает ни сбор, ни исполнение (включая subprocess-запуски `smoke_cli.py`, которые передают `PYTHONPATH` с таким путём).

Рабочий каталог самого workspace тоже содержит кириллицу (`…/Документы/…`) — всё отработало.

---

## 9. Сводка находок

| ID | Severity | Находка | Доказательство |
| :--- | :--- | :--- | :--- |
| **T1** | 🔴 **blocker** | `00_AGENT_OVERVIEW_AND_STATUS.md` заявляет «188 passed, 0 failed»; фактически **2 failed, 186 passed** (exit 1), стабильно | `01_*`, `02_*` |
| **T2** | 🔴 **blocker** | Из чистой установки по инструкции (`pip install -e ".[gui,dev]"`) тесты **не собираются** (exit 2): не объявлены `httpx2` и `reportlab` | `25_*` |
| **T3** | 🔴 high | Вкладка «Платформа BAIAS» мертва: `nav('baias')` → `ReferenceError: loadBaiasView is not defined`; 0 тестов её касаются | `17_*`, `18_*` |
| **T4** | 🔴 high | Новые маршруты сборки `GET /api/baias/companies` и `POST /api/baias/tools/privacy-scrub` отдают **500**; не покрыты ни одним тестом | `22_*`, `23_*` |
| **T5** | 🔴 high | `CompanyCEO.coordinate_task` — заглушка с литеральными строками; `departments_fin_acc`/`departments_dev_it` не импортируются нигде в `src/`; тест это подтверждает как «OK» | `13_*`, `14_*`, `16_*` |
| **T6** | 🟠 medium | `test_deepseek_live.py` пропускает сетевой тест и возвращает exit 0; в документе засчитан как «PASS» | `07_*` |
| **T7** | 🟠 medium | Регрессия обратной совместимости: жёсткий `provider="deepseek"` при одном OpenRouter-ключе → 422. Видна пользователю | §1.6 |
| **T8** | 🟠 medium | Coverage не настроен; при разовом прогоне 75 %, `cli.py` 27 %, `webapp.py` 58 % — интеграционные слои покрыты хуже всего | `04_*` |
| **T9** | 🟡 low | Нет CI-конфигурации, нет lock-файла, нет `conftest.py`; 121 `ResourceWarning: unclosed database` | `12_*`, `24_*` |
| **T10** | 🟡 low | `smoke_gui.py` проверяет наличие подстроки в JS, а не связность UI | `06_*` |

### Что подтвердилось из заявленного

✅ счётчики тестов по модулям (20/14/7/9/11/3) — **точны**;
✅ `smoke_cli.py` PASS — **настоящий**, содержательный;
✅ `smoke_gui.py` PASS — **настоящий** (сервер поднимается), но слаб по глубине;
✅ воспроизводимость из пути с кириллицей и пробелами — **работает**;
✅ отсутствие флаков — **подтверждено** (3/3 идентичных прогона);
✅ тесты быстрые (~18 с) и в основном честные по мокам.

### Чего **не** удалось проверить

- `docker compose --profile test run tests` — нет Docker.
- `test_deepseek_live.py` в сетевой части — нет ключа и запрет на реальные траты.
- Поведение в браузере — оценивалось статическим анализом и исполнением `app.js` в Node с DOM-заглушкой, не в реальном браузере.

---

## 10. Приоритеты исправления (для P0/P1/P2-плана капитана)

**P0 (блокеры, до любых заявлений о готовности):**
1. Обновить `00_AGENT_OVERVIEW_AND_STATUS.md` и `01_ИНСТРУКЦИЯ…`: убрать «188 passed, 0 failed», указать фактический статус. Запретить публиковать статус без приложенного лога.
2. Починить манифест: добавить `httpx2` и `reportlab` в extras `dev`/`all`; пришпилить `starlette`/`fastapi`; добавить lock-файл (`pip freeze` / `uv lock`).
3. Починить `list_companies()` (`instances_root` → `instances_dir`) и `privacy_scrub_endpoint` (`scrub_with_result`); добавить тесты на оба.

**P1:**
4. Реализовать `loadBaiasView()` (или убрать пункт меню) и **добавить E2E-тест UI** — например, Node-прогон `app.js` с проверкой «каждая `load*()`, вызываемая в `nav()`, определена» (скрипт из `18_*` годится как основа регрессионного теста).
5. Добавить интеграционный тест «отдел → CEO → артефакт»: подключить `departments_fin_acc`/`departments_dev_it` к `coordinate_task` и проверять числа, а не наличие ключей в словаре.
6. Разобраться с регрессией `config.py:64`: восстановить обратную совместимость либо явно требовать `ADC_ROUTER_PROVIDER` и обновить тесты.
7. `test_deepseek_live.py`: возвращать ненулевой код (или отдельный маркер `SKIPPED`) для пропущенной сетевой части.

**P2:**
8. Настроить coverage с порогом (например, 70 % по `src/`) + `--cov-fail-under` для регрессий.
9. Добавить CI (GitHub Actions/GitLab CI): `pip install -e ".[all]"` → `pytest` → оба smoke-скрипта. Класть лог в артефакт сборки.
10. `conftest.py` с общими фикстурами; закрыть sqlite-соединения (121 `ResourceWarning`).
11. Углубить `smoke_gui.py`: открывать каждую вкладку и проверять отсутствие `ReferenceError` в консоли.

---

## Приложение: реестр сырых логов

| Лог | Содержимое |
| :--- | :--- |
| `00_install.log` | точные команды установки venv и пакетов |
| `01_pytest_repeat_V2.log` | 3 полный прогона pytest (флаки) |
| `02_pytest_control_prior_build.log` | контрольный прогон прошлой сборки — 188 passed |
| `03_collect_counts.log` | `--collect-only`, разбивка по файлам |
| `04_coverage.log` | `--cov=ai_dev_company --cov-report=term-missing` |
| `05_smoke_cli.log` | smoke_cli.py PASS |
| `06_smoke_gui.log` | smoke_gui.py PASS |
| `07_live_offline.log` | test_deepseek_live.py, офлайн-часть |
| `08_env_placeholder_diagnosis.log` | плейсхолдер ключа в `.env` |
| `09_shipped_env_behavior.log` | `adc doctor` на поставляемом `.env` |
| `10_shipped_env_diag.log` | диагностика `.env` обеих редакций |
| `11_pytest_cyrillic_spaces.log` | прогон из пути с кириллицей и пробелами |
| `12_ci_lock_hygiene.log` | отсутствие CI/lock/conftest |
| `13_wiring_departments.log` | AST: отделы не импортируются в `src/` |
| `14_ceo_departments_runtime.log` | runtime-доказательство отсутствия отделов |
| `15_ceo_tests_assertions.log` | assertions в CEO-тестах |
| `16_false_green_ceo_contributions.log` | runtime: contributions — литералы |
| `17_false_green_loadbaiasview_static.log` | статический анализ `loadBaiasView` |
| `18_false_green_loadbaiasview_dynamic.log` | Node: `nav('baias')` → `ReferenceError` |
| `19_mock_density.log` | плотность моков по файлам |
| `20_baias_routes_e2e.log` | реальное приложение, `/api/baias/*` |
| `21_list_companies_untested.log` | `list_companies` не покрыт; `instances_root` vs `instances_dir` |
| `22_baias_route_matrix.log` | матрица ответов маршрутов (500 у двух новых) |
| `23_500_root_causes.log` | типы исключений за 500 |
| `24_warnings.log` | 121 `ResourceWarning` |
| `25_documented_install.log` | дословная установка по инструкции → exit 2 → 2 failed |
