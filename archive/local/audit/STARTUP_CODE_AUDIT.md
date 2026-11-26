# BAIAS Startup Platform v1.0 — аудит кода и проверка закрытия находок прошлой сборки (t2)

**Серия:** повторный аудит после `audit/CODE_AUDIT.md` (сборка «DeepSeek Edition», 173 файла).
**Исполнитель:** `code-auditor`, задача t2, attempt `c211ecef`.
**Объект:** `audit/startup-platform/baias-platform` (92 файла, 1 182 184 B, 20 983 строки; zip sha256 `43a15ed0…1397b4`).
**Источник факта «что изменилось»:** `audit/STARTUP_INVENTORY.md` (t1): изменены ровно 7 файлов, остальные 85 побайтно идентичны.

---

## 0. Главный вывод

**Демонстрируемого закрытия находок прошлого аудита по коду нет.** Все 10 находок C-01…C-10 **подтверждены без изменений**: модули, в которых они находятся (`company_ceo_and_api.py`, `departments_dev_it.py`, `departments_fin_acc.py`, `quality_and_privacy.py`, `baias_core.py`, `budget.py`, `orchestrator.py`), побайтно идентичны прошлой сборке — сравнение `cmp -s` по каждому файлу показало 0 отличий (t1, §2). Изменённые 7 файлов (`config.py`, `router.py`, `openrouter_proxy.py`, `webapp.py`, `cli.py`, `web/app.js`, `web/index.html`) относятся только к CLI/настройкам/вэбу и к находкам C-01…C-10 не имеют отношения: это чистый откат DeepSeek-ветки.

Архитектурный разрыв (C-01) **сохраняется в полном объёме и в обновлённых модулях тоже**: `webapp.py` подключает `create_baias_router` (`webapp.py:473-475`) — но сам роутер по-прежнему не импортирует ни один отдел; отделы (`departments_dev_it`, `departments_fin_acc`, `quality_and_privacy`, `baias_core`) импортируются **только тестами**; `CompanyCEO.coordinate_task` по-прежнему пишет «prepared primary deliverable» и ставит `COMPLETED` без вызова отделов и без LLM (`company_ceo_and_api.py:1298-1345`).

**Оценки: архитектура 3/10** (в прошлой сборке 5 — снижена из-за того, что разрыв теперь подтверждён и не закрыт, а «сиротские» модули составляют 61 % кода ядра), **корректность 5/10** (без изменений: продуманные защиты router/ai_planner сохранены, но логика отделов и CEO — заглушки и выдуманные данные).

**Коротко о новых находках:** единственных три новых: V-01 [low] `.env` без завершающего конца строки → GUI-сохранение настроек приклеивает следующую пару ключ=значение к комментарию; V-02 [low] удаление `--provider` из `adc setup` сделало невозможной настройку OmniRoute через CLI; V-03 [low] `Settings.openrouter_api_key` без `.strip()` в отличие от `router.py:43`. Плюс F-02 из t1 (устаревший `ADC_ROUTER_PROVIDER=deepseek` → старт CLI падает с `ValueError`) — воспроизведено повторно (см. §4).

---

## 1. Таблица закрытия находок C-01 … C-10

Легенда: **❌ не закрыта** — код не менялся; **◐ частично** — снята только «обвязка»; **✅ закрыта** — проверено кодом и/или прогоном.

| ID | Находка прошлого аудита | Было | Стало | Статус | Доказательство |
|---|---|---|---|---|---|
| **C-01** | blocker: два несовместимых «ядра», 4 740 из 7 778 строк (61 %) не в живом пути, ни одного API-маршрута к отделам | `baias_core`, `departments_*`, `quality_and_privacy` не импортируются рабочими модулями; 9 маршрутов `/api/baias/*`, отделов нет | То же. `grep` по `src/` (кроме самих этих модулей) — **0** импортов этих 4 модулей. В `create_baias_router` по-прежнему **10** маршрутов (`/modes`, `POST/GET /companies`, `/companies/{id}`, `.../mode`, `.../keys` ×2, `.../tasks` ×2, `.../assistant-cycle`, `/pricing/quote`) — **ни одного** к отделу; `coordinate_task` — не маршрут, вызывается только из теста | **❌ не закрыта** | `grep -rn "baias_core\|departments_dev_it\|departments_fin_acc\|quality_and_privacy" src/` → только определения; `grep -n "@router\." company_ceo_and_api.py` → 10 маршрутов, отделов нет |
| **C-02** | blocker: `CompanyCEO.coordinate_task` — заглушка, ставит `COMPLETED` и создаёт артефакт без работы | «Lead department '…' prepared primary deliverable», «Participant department '…' verified constraints and co-signed section» | Тот же код дословно: `company_ceo_and_api.py:1307-1313` — строки-константы, `:1319-1324` — безусловный `status="COMPLETED"`, `:1327-1341` — артефакт `task_<id>_result.json` с этими же константами в `contributions`. Ни вызова отделов, ни LLM, ни проверки критериев | **❌ не закрыта** | `company_ceo_and_api.py:1298-1345`; повторяет прошлый вывод C-02 |
| **C-03** | high: `run_cycle` подставляет выдуманные метрики и сохраняет их в профиль | `planned_expenses=limit*0.95`, `tax_obligation=revenue*0.06`, `primary_docs_verified=42`, `releases_completed=2`, `velocity=55`, `uptime=99.95` | Те же дефолты: `company_ceo_and_api.py:1738` (`revenue*0.06`), `:1741-1743` (`primary_docs_verified` default 42), `:1759` (`releases_completed` default 2), `:1760-1762` (`velocity_story_points` 55), `:1775-1777` (`uptime_sla_percent` 99.95). **Проверено прогоном:** вход `{"statement": {...}}` без `departments` → `accounting.primary_docs_verified=42`, `development.releases_completed=2, velocity=55`, `it.uptime=99.95, security_incidents=0` — цифры выданы как метрики отдела | **❌ не закрыта** | `sed -n '1700,1790p' company_ceo_and_api.py` + прогон `MonthlyAssistantCycle(m).run_cycle(...)` (см. §5) |
| **C-04** | high: fallback-мастер-секрет `baias-default-platform-master-secret-v1.3-high-entropy` + самодельный XOR-keystream+HMAC вместо AES-GCM | `company_ceo_and_api.py:774` | Тот же секрет на той же строке: `os.environ.get("BAIAS_PLATFORM_MASTER_KEY") or "baias-default-platform-master-secret-v1.3-high-entropy"` (`:771-775`); криптосхема без изменений: `_derive_keys` — PBKDF2-HMAC-SHA256 (`:797`), `_xor_keystream` — HMAC-keystream XOR (`:809-822`), `_encrypt`/`_decrypt` — HMAC-SHA256 tag (`:825-858`). Зашифрованные ключи всех установок **расшифровываются публично известным секретом** | **❌ не закрыта** | `sed -n '760,800p'`; `grep -n "_xor_keystream\|baias-default-platform-master-secret" company_ceo_and_api.py` |
| **C-05** | high: `CityDatabase` засеяна вымышленными рыночными данными с несуществующим `samara-analytics.ru`, отдаётся как district_claims | 5 районов Самары, `source_url` на `samara-analytics.ru` | То же: `departments_dev_it.py:125-213` — те же 5 районов, те же `https://samara-analytics.ru/market/2026-q4/{leninsky,oktyabrsky,promyshlenny,samarsky,sovetsky}` (`:142,159,176,193,210`); **`seed_samara=True` по умолчанию** в `__init__` (`:94`) и, что важнее, в `ITDepartment.__init__`: `CityDatabase(db_path=":memory:", seed_samara=True)` (`:830`). Заявленная дата снимка `date(2026,10,15)` (`:103,125`) — «свежая» относительно `2026-11-05` | **❌ не закрыта** | `sed -n '85,230p' departments_dev_it.py`; `grep -n "seed_samara\|samara-analytics"` |
| **C-06** | high: `ITDepartment.execute_and_deliver` не исполняет код и не копирует файлы; `layer3_package_complete=True` безусловно; `auth_configured` — параметр, а не проверка | `delivered_files=sorted(code_files.keys())`, `layer3_package_complete=True` (1822), `auth_configured=True` по умолчанию | То же: `departments_dev_it.py:1822` — `"layer3_package_complete": True` без условия; `:1853` — `delivered_files=sorted(code_files.keys())` (файлы не записываются на диск и не проверяются); `:1704` — `auth_configured: bool = True` по умолчанию, значение прокидывается в отчёт как факт (`:1694 auth_verified=bool(auth_configured)`); `:1716` — дата `date(2026,11,5)` зашита. Единственное реальное поведение — блокировка по `layer1` (тесты) и `layer2` (регэкспы) | **❌ не закрыта** | `sed -n '1699,1860p' departments_dev_it.py` |
| **C-07** | medium: модель финансов противоречива (`total_out` без unearned advances, «реальная прибыль» = rev−advances−OPEX, `closing_balance` считается от opening) | `departments_fin_acc.py:325-328,413-417,451` | Дословно те же строки: `:325 total_out = opex + capex + loan_service`; `:326 net_cf = rev − total_out`; `:327 real_profit = rev − unearned_advances − opex`; `:451 closing_balance=round(float(closing_balance),2)` | **❌ не закрыта** | `sed -n '260,460p' departments_fin_acc.py` |
| **C-08** | medium: `release(unknown=True)` → статус `unknown` навсегда, возврат только ручным `adc budget-reconcile`, нет автосверки | `budget.py:166-175` | То же (`budget.py:166-175`, `reconcile_unknown` с `by`/`reason` — ручной `:124-150`). Кроме того, `unknown` учитывается как расход в `status()` (`:55,91`), т. е. блокирует бюджет до ручной сверки — поведение осознанное, но автоматики нет | **❌ не закрыта** | `sed -n '150,180p' budget.py` |
| **C-09** | medium: устаревшие ставки и зашитые даты (`date(2026,11,5)` в 5 местах, патент 45 000, цены DeepSeek) | `departments_fin_acc.py:850-861`, `departments_dev_it.py:313/721/850/1071/1716`, `deepseek_direct.py` | **Частично:** цены/модели DeepSeek удалены вместе с модулем (✅). Налоговые константы и даты **не тронуты**: `departments_fin_acc.py:821 patent_fixed_tax_rub=45_000.0`, `:859 profit_tax = net_profit * 0.25`, `:858 vat_estimate = (in−out)*20/120`; `date(2026,11,5)` — `departments_dev_it.py:313,721,850,1071,1716` | **◐ частично** (снята только DeepSeek-часть) | `grep -n "date(2026" src/ai_dev_company/*.py` → 6 мест; `grep -n "45_000\|0\.25" departments_fin_acc.py` |
| **C-10** | medium: фиктивное согласование: CRITICAL-диспут глушится при наличии dev-диспута; акты сразу `PENDING_CLIENT_SIGNATURE`; `DemoDepartmentStub` сам ставит «ГОТОВО К ПРИЁМКЕ» | `company_ceo_and_api.py:1498-1502,1811-1813`, `baias_core.py:1459-1460` | Глушилка `not any(d.metric_name == "development_planned_expenses_vs_finance_limit" and dev_planned > total_available_limit ...)` — **на месте** (`:1498-1502`); акт создаётся безусловно со `status="PENDING_CLIENT_SIGNATURE"`, `requires_client_signature=True` (`:1805-1813`); `DemoDepartmentStub` и метка «ГОТОВО К ПРИЁМКЕ» в `baias_core.py` — файл побайтно идентичен | **❌ не закрыта** | `sed -n '1490,1510p;1805,1830p' company_ceo_and_api.py`; `cmp` от t1 |

**Проверка прогоном (ключевое доказательство по C-03 и C-10):**

```
Демо-цикл с ТОЛЬКО выпиской (revenue=150 000, cash=95 000, limit=60 000) и БЕЗ данных отделов:
disputes: []
accounting {'planned_expenses': 5700.0, 'approved_limit': 6000.0, 'tax_obligation': 9000.0, 'primary_docs_verified': 42}
development {'planned_expenses': 28500.0, 'approved_limit': 30000.0, 'releases_completed': 2, 'velocity_story_points': 55}
it {'planned_expenses': 11400.0, 'approved_limit': 12000.0, 'uptime_sla_percent': 99.95, 'security_incidents': 0}
finance {...}
```

То есть отчёты отделов за отчётный период заполнены **придуманными** значениями (42 документа, 2 релиза, velocity 55, uptime 99.95, 0 инцидентов), и ни одного спора не возникло — клиенту они выдаются как факты месяца. Это именно то, что запрещает §7.3 ТЗ («без источника цифра не выпускается»).

---

## 2. Демонстрационного исправления нет: почему

| Механизм | Проверка | Результат |
|---|---|---|
| Модули BAIAS подключены к живому коду | `grep -rn "<module>" src/ --include=*.py` минус сами модули | 0 совпадений |
| Маршруты к отделам | `grep -n "@router\." company_ceo_and_api.py` | 10 маршрутов, все про компании/ключи/задачи/цикл/цену — **ни одного** `/departments/...` |
| Вызов отдела из CEO | `coordinate_task` | только строковые заготовки, отделы не вызываются |
| Связь `baias_core` с `company_ceo_and_api` | `from .baias_core import` нигде | нет |
| Тесты как «доказательство» | `test_company_ceo_and_api.py:299-304` | тест **закрепляет заглушку**: `assertEqual(coordinated["task"]["status"], "COMPLETED")` и проверяет только наличие ключей `contributions` — зелёный тест маскирует C-02 |
| Демо-цикл без ввода | прогон §1 | выдуманные метрики выдаются как факты |

Прямоугольной связности `webapp.py → create_baias_router → (CompanyCEO, CompanyTaskQueue, ClientKeyVault, MonthlyAssistantCycle)` **нет** с отделами `departments_*`/`quality_and_privacy` — это два независимых дистрибутива кода в одной папке.

---

## 3. Состояние изменённых модулей (7 файлов)

Все 7 — откат DeepSeek-ветки (t1 §2). Качество самих модулей при этом **не пострадало**, кроме двух мелких регрессий (V-01, V-03) и одной функциональной потери (V-02).

| Модуль | Что стало после отката | Оценка |
|---|---|---|
| `config.py` (82 строки) | Дефолты openrouter/omniroute, без автопровайдера; `ADC_OPENROUTER_ENABLED` по умолчанию `false` (лучше, чем раньше); ключ читается только из `OPENROUTER_API_KEY` | 7/10 − |  **V-03:** ключ не `.strip()`, при `OPENROUTER_API_KEY=" sk-…"` пробел попадёт в заголовок `Authorization`. **V-04:** удалены 4 строки, но `_load_dotenv` по-прежнему молча принимает любой не-ASCII ключ (как и раньше) |
| `router.py` (323 строки) | Убрана DeepSeek-ветка; fail-closed на отсутствие цены (`:198-207`), сохранение резерва при unknown usage (`:269-279,300-307`), `usage.include` теперь всегда | 8/10 — сильная часть, не тронута |
| `openrouter_proxy.py` (399 строк) | Убрана DeepSeek-ветка; теперь **всегда** требуются `pricing.prompt/completion` **и** `supported_parameters` с `tools` — строгость вернулась к лучшему состоянию | 8/10 |
| `webapp.py` (1198 строк) | `_safe_error` (`:98-104`) по-прежнему **не** маскирует общий `sk-…`/`sk-proj-…` (S-04 жива); 20 × `except Exception` (было 6 по прошлому аудиту — учёт изменился, но широкое перехватывание стало заметнее: `:300, 325, 384, 517, 642, 676, 824, 902, 971, 990, 1026, 1037, 1053, 1197`); `_runtime()` по-прежнему создаёт `Settings.from_env()` и `_create_runtime` на **каждый** запрос (`:91-97`) | 6/10 |
| `cli.py` (810 строк) | `--provider` удалён из `setup` (`:520-523`), остальной `setup` — только OpenRouter | 7/10 − | **V-02:** OmniRoute из CLI больше не настроить: `adc setup` жёстко пишет `ADC_OPENROUTER_BASE_URL=https://openrouter.ai/api/v1` (`:183`) — для `omniroute` это неверно, при этом README/INSTALL описывают OmniRoute только через GUI |
| `web/app.js` (434 строки) | Проще и честнее: нет DeepSeek-подсказок; переключение URL только между двумя шлюзами | 7/10 (F-03 t1 про порядок options — в `index.html`) |
| `web/index.html` (132 строки) | Убран `<option value="deepseek">`; порядок опций теперь omniroute → openrouter при дефолте openrouter | 7/10 |

Дополнительно к этим модулям проверены неизменённые, но не содержащие находок C-01…C-10: `opencode.py` (Docker: `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, tmpfs, RW только workspace, ключ через локальный сокет-прокси `:182-187`), `openrouter_proxy.py` (одноразовый токен `secrets.token_urlsafe(32)`, allow-list путей `:182-198,331-334`, без логирования `:147`), `git_workspace.py` (`shell=True` нет — `grep -rn "shell=True" src/` даё1 совпадение только в строковых константах регэкспов `quality_and_privacy.py:690` и `departments_dev_it.py:1483`). Это по-прежнему сильная часть сборки.

---

## 4. Новые находки

**F-02 [medium] (из t1, подтверждено повторно) — устаревший `ADC_ROUTER_PROVIDER=deepseek` валит все CLI-команды на старте.**
`config.py:78` отдаёт переменную как есть; `cli._create_runtime` (`cli.py:39-42`) → `router.py:47-48` `raise ValueError("ADC_ROUTER_PROVIDER must be 'openrouter' or 'omniroute'")`. Воспроизведено: `ADC_ROUTER_PROVIDER=deepseek adc budget` → `FAILED: ValueError : ADC_ROUTER_PROVIDER must be 'openrouter' or 'omniroute'`; при дефолтном окружении `adc budget` работает. Для пользователя, обновляющегося с прошлой сборки (её `.env` писал именно `ADC_ROUTER_PROVIDER=deepseek`), это «сломалось после обновления» без подсказки. **Исправление:** валидировать в `Settings.from_env()` с явным сообщением о миграции.

**V-01 [low] — `.env` без завершающего перевода строки → обрезание последней пары.**
`cli._write_env_settings` (`cli.py:55-78`) добавляет пару `KEY=value` в конец файла (`:70-73`), а затем `"\n".join(output).rstrip() + "\n"` (`:74`). Если исходный `.env` последней строкой имел комментарий без `\n` (частый случай после `cat`/`printf`), то `read_text().splitlines()` даёт последний элемент «# комментарий», а запись получается `...\n# комментарийKEY=value\n` — **пара `KEY=value` приклеивается к комментарию, то есть настройка молча теряется**. `Settings` читает `.env` построчно и считает строку комментарием (`config.py:7-22`), поэтому сохранённый ключ после перезапуска не подхватится. Замечено при разборе CLI, реальный триггер: сохранить настройки из GUI/`adc setup` в `.env`, где последняя строка — комментарий без перевода строки. **Исправление:** перед `rstrip()` проверять, что последняя строка не является комментарием; проще — `output = [line.rstrip("\n") for line in existing]` + гарантированный `"\n"` после каждой строки.

**V-02 [low] — CLI больше не умеет настраивать OmniRoute.**
После удаления `--provider` в `cli.py:520-523` `adc setup` всегда пишет OpenRouter-конфигурацию (`cli.py:180-190`): `ADC_OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`, модель `openrouter/<id>`. Для пользователя, чей `.env` настроен на OmniRoute, повторный запуск `adc setup` **перезапишет его на OpenRouter** без вопроса. Документация (`README.md:53-57`) предлагает настраивать OmniRoute только через GUI — это осознанный выбор, но он нигде не назван ограничением, и `adc setup` не проверяет текущего провайдера. **Исправление:** при `router_provider=omniroute` отказывать/спрашивать явно, либо вернуть `--provider`.

**V-03 [low] — `Settings.openrouter_api_key` не нормализуется.**
`config.py:76` `openrouter_api_key=os.getenv("OPENROUTER_API_KEY", "")` — без `.strip()`, хотя `router.py:43` делает `api_key.strip()`, а раньше в прошлой сборке ключ проходил через `.strip()` (`config.py:61-63` старой версии). Пробел/`\r` из Windows-`.env` попадёт в `Authorization: Bearer …` внутри прокси, где ключ используется без strip. **Исправление:** `.strip()` в `from_env`.

**Примечание (не находка, но важно для оценки):** `security.validate_command` (`security.py:13-21`) по-прежнему **не используется** ни в одном пути исполнения (S-10 прошлого security-аудита); `ensure_within_workspace` используется (`opencode.py:65,90`). Три `.pyc`-мусора, появившиеся было от прогона t1, удалены — сборка возвращена к 92 файлам.

---

## 5. Оценки по осям

| Ось | Прошлая сборка | v1.0 | Обоснование |
|---|---|---|---|
| **Архитектура** | 5 | **3** | Разрыв «два дистрибутива в одной папке» не только не закрыт, но окончательно закреплён: по новой сборке `baias_core` (1 653 строки) + `departments_dev_it` (1 860) + `departments_fin_acc` (914) + `quality_and_privacy` (1 317) = **5 744 строки из 13 111 строк `src/`, т. е. 44 % кода пакета недостижимы из живого приложения**. `webapp.py` подключает `/api/baias/*`, но оттуда не ведёт ни один путь к отделам. Слоистость внутренних модулей (`router`/`budget`/`ai_planner`/`opencode`/`git_workspace`) неплохая, но пакет в целом — не одно приложение. |
| **Корректность** | 5 | **5** | Сильные fail-closed защиты router/ai_planner/proxy сохранены дословно; но `coordinate_task` и `run_cycle` выдают выдуманные данные как факты, `execute_and_deliver` не исполняет и не копирует код, финансовая модель противоречива. Доказательства воспроизведены прогоном в этой сессии. Изменённые 7 файлов корректны, но к корректности ядра это не относится. |
| **Покрытие ТЗ** | 4 | **4** | Не пересматривал глубоко, но по C-01/C-02/C-03: §7.3 («без источника цифра не выпускается»), CORE-02..05, DEV-01..06, FIN-01..04, IT-01..06 по-прежнему «реализованы, но не подключены» или заглушены. |
| **Качество кода** | 7 | **7** | `except Exception` 20× в `webapp.py` (было 6 по старому подсчёту — см. §3), `dict[str, Any]` везде, но docstring'и с ID ТЗ, 0 TODO, нет `shell=True`. |
| **AT_итог по коду** | 5 | **4** | Снижение на 1 балл: в прошлый раз сборка хотя бы заявляла новую систему; теперь позиционируется как «v1.0 Startup Platform», а по коду это та же DeepSeek-сборка минус DeepSeek-провайдер. |

> Оговорка: оценка архитектуры 3/10 — следствие того, что «v1.0» позиционируется как платформа BAIAS (компании, отделы, CEO, ежемесячный цикл), и по этим функциям приложение не работает. Если оценивать только оркестратор ADC, он заслуживает 6–7/10, как и раньше.

---

## 6. Что именно требуется, чтобы C-01…C-10 закрылись

1. **C-01:** добавить в `create_baias_router` маршруты `POST /companies/{id}/departments/{dept}/run` и (или) `DepartmentGateway`, импортирующий `departments_*`; подписать ожидаемые входы на факты компании и возвращать «отчёт отдела» с явными `source` на каждый факт.
2. **C-02:** заменить `coordinate_task` на реальный вызов отделов + LLM, либо (минимально безопасно) — `raise NotImplementedError` с записью задачи в `BLOCKED`; тест, закрепляющий `COMPLETED`-заглушку (`test_company_ceo_and_api.py:299-304`), переписать.
3. **C-03:** для всех метрик `dept_in.get(...)` заменить дефолты на `None` + `DataUnavailable` и не создавать отчёт отдела без входа; в отчёте отдельно указывать `values_source`.
4. **C-04:** `BAIAS_PLATFORM_MASTER_KEY` обязателен, `AESGCM` из `cryptography`, тест на отказ старта без ключа.
5. **C-05:** `seed_samara=False` по умолчанию и тест «пустая база → отказ по данным».
6. **C-06:** `layer3_package_complete` по факту проверки файлов на диске; `auth_configured` — результат проверки, а не параметр.
7. **C-07:** сократить модель: `net_cf = rev − advances − total_out`, `real_profit = rev − advances − opex`, closing от opening.
8. **C-08:** автосверка по `usage` провайдера при наличии `provider_reported`, ручная — как fallback.
9. **C-09:** `as_of_date` из конфигурации/фактов, ставки — из конфигурации, а не констант.
10. **C-10:** разрешить CRITICAL-диспут независимо от dev-диспута, не создавать акт без данных, `DemoDepartmentStub` не ставит приёмку.

---

## 7. Как воспроизвести (исполненные команды)

```bash
cd audit/startup-platform/baias-platform
# 1) импортируют ли рабочие модули BAIAS-отделы
grep -rn "baias_core\|departments_dev_it\|departments_fin_acc\|quality_and_privacy" src/ --include=*.py
# 2) маршруты к отделам
grep -n "@router\." src/ai_dev_company/company_ceo_and_api.py        # 10 шт., отделов нет
# 3) заглушка CEO и выдуманные метрики
sed -n '1298,1345p' src/ai_dev_company/company_ceo_and_api.py
sed -n '1736,1780p' src/ai_dev_company/company_ceo_and_api.py
# 4) мастер-секрет и криптосхема
sed -n '760,860p' src/ai_dev_company/company_ceo_and_api.py
# 5) сид Самары и execute_and_deliver
sed -n '85,230p;1699,1860p' src/ai_dev_company/departments_dev_it.py
# 6) финансы
sed -n '320,330p;815,865p' src/ai_dev_company/departments_fin_acc.py
# 7) эмпирика: демо-цикл с одной выпиской
PYTHONPATH=src ../../.venv/bin/python - <<'PY'
import pathlib
from ai_dev_company.company_ceo_and_api import CompanyInstanceManager, MonthlyAssistantCycle
m = CompanyInstanceManager(pathlib.Path("/tmp/t2demo/baias")); m.create_company("demo_rep","Demo","D")
s = MonthlyAssistantCycle(m).run_cycle("demo_rep","2026-10",
      {"statement":{"revenue":150_000.0,"cash_balance":95_000.0,"available_limit":60_000.0}})
print([(d["severity"], d["metric_name"]) for d in s.disputes])
for k in ("accounting","development","it"): print(k, s.department_reports[k]["key_metrics"])
PY   # => disputes: []; primary_docs_verified=42; releases_completed=2; velocity=55; uptime=99.95
# 8) устаревший провайдер
ADC_ROUTER_PROVIDER=deepseek adc budget   # ValueError: ADC_ROUTER_PROVIDER must be 'openrouter' or 'omniroute'
# 9) полный прогон (t1)
PYTHONPATH=src ../../.venv/bin/python -m pytest -q -p no:cacheprovider   # 185 passed
```

**Ограничения:** живой OpenRouter/OpenCode/Docker не запускались (нет ключа/Docker/opencode); аудит — по коду, статическому анализу и локальным прогонам. `.pytest_cache` и `__pycache__`, возникшие не от меня (из t1-прогона), удалены, сборка — 92 файла.
