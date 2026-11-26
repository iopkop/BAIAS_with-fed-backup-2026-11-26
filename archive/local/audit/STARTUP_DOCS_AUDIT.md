# Аудит документации и установки — BAIAS Startup Platform v1.0 (новая сборка)

**Объект:** `audit/startup-platform/baias-platform` (распаковка `~/Загрузки/BAIAS_Startup_Platform_v1.0.zip`, 92 файла, 1 182 184 B, sha256 zip `43a15ed0…1397b4`).
**Сравнение:** с прошлым аудитом документации — `audit/DOCS_AUDIT.md` (сохранён как `audit/_raw/DOCS_AUDIT_prev.md`) и со старой сборкой `audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition`.
**Зависимости (приняты как источник):** t1-инвентарь (`audit/STARTUP_INVENTORY.md`); артефакты прогонов тестов — `audit/_raw/startup-pytest.txt` (185 passed, 14 subtests).
**Сырые доказательства:** `audit/_raw/docs/DOCS_RAW_EVIDENCE.md`.
**Метод:** побайтовая сверка документов (`cmp`) со старой сборкой; чтение всех 8 документов `docs/` + README (152 стр.) + `original-materials/START_HERE_RU.md` + примеры; сверка каждой команды/флага/эндпоинта/поля с кодом (`cli.py`, `webapp.py`, `company_ceo_and_api.py`, `quality_and_privacy.py`, `router.py`, `config.py`, `pyproject.toml`, `docker-compose.yml`); **живые прогоны** CLI и GUI/API в офлайн-venv (`audit/.venv`, Python 3.13.5, `PYTHONPATH=src`, `DEEPSEEK_API_KEY`/`OPENROUTER_API_KEY` сняты). Docker/живые вызовы LLM не выполнялись.

---

## 0. Главный вывод

**Ситуация хуже, чем выглядит по диффу.** В новой сборке не изменился ни один документ (см. §1), но из архива **удалены три ключевых документа установки**: `.env.example`, `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md` и `.env`. При этом:
1. README.md и все 7 файлов `docs/` **побайтно идентичны** старой сборке — ни одно из 9 нонсенсов/ошибок прошлого DOCS_AUDIT не исправлено, а упоминаний BAIAS/DeepSeek по-прежнему **0** (было 0 — стало 0).
2. Мастер установки `adc setup` **больше не принимает `--provider` вообще** (флаг удалён из argparse вместе с DeepSeek-ядром): документированная команда теперь падает **раньше** — `error: unrecognized arguments`, вместо прошлого «молча игнорируется».
3. `cp .env.example .env` — шаг №1 установки в **README:38 и INSTALL_LINUX_RU.md:24** — теперь ссылается на **удалённый** файл: документированная установка ломается непосредственно в блоке быстрого старта.
4. Единственная пользовательская инструкция на русском (224 стр. «BAIAS v1.0») **в архив не входит**; в `~/Загрузки` лежат только `.docx`-редакции того же текста (`ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md.docx` и сокращённая `…_v1.0.md.docx`), описывающие DeepSeek-сборку, которой в этом архиве нет.
5. Новый живой REST API `/api/baias/*` (10 маршрутов, ~2300 стр. кода) **не описан ни в одном документе сборки** (0 упоминаний «baias» в 9 документах).

Итог: из поставки ушли 224 строки единственной пользовательской инструкции (и `.env.example`), не появилось ни одного нового или обновлённого документа, при этом код получил новый слой BAIAS и REST API. **Общая оценка документации: 3.0/10** (прошлый аудит: 5.0/10; разница объяснена в §7 — это не «код стал хуже», а три документа удалены без замены при неизменных остальных).

---

## 1. Состав и целостность документации новой сборки

| Документ | Строк | Статус в новой сборке | Изменён относительно старой сборки? |
|---|---:|---|---|
| `README.md` | 152 (24 044 B) | единственная точка входа в архиве | **нет**, `cmp` IDENTICAL |
| `docs/INSTALL_LINUX_RU.md` | 222 (17 143 B) | установка Linux | нет, IDENTICAL |
| `docs/STATUS_REPORT_RU.md` | 93 (17 510 B) | «отчёт 26 октября 2026», версия 0.4.2 | нет, IDENTICAL |
| `docs/GUI_AUDIT_RU.md` | 72 (11 365 B) | аудит GUI, 0.5.0 | нет, IDENTICAL |
| `docs/GUI_RU.md` | 71 (8 755 B) | руководство GUI | нет, IDENTICAL |
| `docs/ARCHITECTURE.md` | 55 (9 280 B) | архитектура 0.4.2 | нет, IDENTICAL |
| `docs/BACKUP_RESTORE_RU.md` | 42 (3 474 B) | backup/restore | нет, IDENTICAL |
| `docs/SECURITY.md` | 38 (9 737 B) | политика безопасности 0.4.2 | нет, IDENTICAL |
| `original-materials/START_HERE_RU.md` | 54 (8 230 B) | исторический transfer pack | нет, IDENTICAL |
| `examples/first_live_project_spec.md` | 30 | smoke-ТЗ | нет |
| `examples/b2b-client-finder-spec.md` | 273 | текст ТЗ из PDF | нет |
| **`ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md`** | ~~224~~ | **УДАЛЕНА из архива** | удалена |
| **`.env.example`** | ~~22~~ | **УДАЛЁН** | удалён |
| **`.env`** | ~~~30~~ | удалён (гигиена — плюс) | удалён |
| `Dockerfile.executor` (упоминается 4 документами) | — | **отсутствует и до, и после** | не было |

Итого: 9 документов = 593 строки + README 152 + примеры 303. Артефактов, добавленных в новую сборку: **0**.

---

## 2. Ответы на 9 пунктов контракта

### (1) README.md — есть ли теперь упоминания BAIAS/DeepSeek? — **НЕТ (0/0, без изменений)**
- `grep -ic baias README.md` → **0**; `grep -ic deepseek README.md` → **0**. Заголовок по-прежнему `# AI Dev Company — 0.5.0` (README:1).
- По всей сборке `grep -ril deepseek` (кроме `original-materials`, где только README-копия mvp-0.2) → **0 файлов**; по `docs/*.md` → **0**.
- Факт против README: код содержит целый новый слой BAIAS (`baias_core.py` 66 KB, `company_ceo_and_api.py` 96 KB, `departments_fin_acc.py`, `departments_dev_it.py`, `quality_and_privacy.py`), живые маршруты `/api/baias/*` и таблицы BAIAS в SQLite. README описывает только ADC-оркестратор.
- Внутреннее противоречие сохранилось: README:5 «запустите `adc gui`» vs README:137 «веб-панель … ещё не реализованы». Версия `0.5.0` в README ≠ `BAIAS v1.0` в упаковке.
- **Вывод:** пункт не выполнен; это тот же дефект, что был зафиксирован прошлым аудитом (P0 «сделать README точкой входа под BAIAS»), и он даже усугубился удалением единственной BAIAS-инструкции.

### (2) Есть ли в архиве `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md`? — **НЕТ**
- `unzip -l` / `zipinfo -1 … | grep -i инструкц` → пусто; в распакованном дереве файла нет; в `_raw/inventory/old_files.txt` он был (173 файла старой сборки), в `new_files.txt` (92) — нет.
- В `~/Загрузки` лежат **только `.docx`**: `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md.docx` (377 014 B) и `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ_v1.0.md.docx` (222 437 B), оба созданы 05.11 21:59 — **позже** zip-а (22:52) и вне архива.
- Содержимое: первая редакция == текст удалённого `.md` (224 стр.), вторая — сокращение того же текста (≈101 абзац, те же §1–6, те же 5×«Готово (100%)», те же 188 тестов, `--provider deepseek`, `test_deepseek_live.py`, `.env` DeepSeek; вырезаны таблица REST API §6.2 и Python-примеры §6.3). **Ни одна редакция не описывает содержимое `BAIAS_Startup_Platform_v1.0.zip`** (в архиве нет `.env`, нет `test_deepseek_live.py`, нет провайдера `deepseek`, в GUI нет пункта DeepSeek).
- **Вердикт:** «инструкция для пользователя» существует только как `.docx` вне поставки, устарела относительно архива и не является частью сборки. Для получателя архива (папка `baias-platform`, `.zip` из Загрузок) **нет ни одного документа про BAIAS v1.0**.

### (3) `adc setup --provider deepseek` — читается ли `args.provider` теперь? — **ХУЖЕ, ЧЕМ БЫЛО: флага нет вовсе**
- `grep -n 'args\.provider' src/ai_dev_company/cli.py` → **0 совпадений**; `grep -n -- '--provider'` → **0**. Парсер: `setup.add_argument("--skip-build", …)` — единственный аргумент (cli.py:524-526).
- Живой прогон: `adc setup --provider deepseek --skip-build` → `adc: error: unrecognized arguments: --provider deepseek`, **exit 2**. `adc setup --help` → `usage: adc setup [-h] [--skip-build]`.
- Причина: флаг (объявленный, но мёртвый в старой сборке) удалён вместе с подсистемой прямого DeepSeek. `_setup_command` (cli.py:131-206) жёстко OpenRouter-only: `validate_api_key()` + `available_models()`, запись `OPENROUTER_API_KEY` / `ADC_OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`. `router.py:48` допускает только `openrouter`/`omniroute`.
- Следствие честное с точки зрения кода (мёртвый флаг убран), но **документация об этом не знает**: команда из инструкции (§4 вариант Б) не просто «молча не работает» — она теперь отвергается argparse'ом; и DeepSeek-путь из инструкции (§2, §4) недостижим в принципе.
- Для OpenRouter ветка документации верна (см. §4 README/INSTALL).

### (4) Примеры кода: `scrub()` vs `scrub_with_result()`, `total_inflow` vs `total_income` — **не исправлено, документация по-прежнему сломана**
- Код побайтно идентичен старой сборке. Живая проверка API:
  - `PIIScrubber().scrub(text)` → **tuple** `(text, mapping)`, `hasattr(result,"scrubbed_text") == False`; документированный `clean.scrubbed_text` → **`AttributeError: 'tuple' object has no attribute 'scrubbed_text'`**.
  - Корректный API `/scrub_with_result().scrubbed_text` существует и работает → `'Клиент <PERSON_1>, ИНН <INN_1>, тел. <PHONE_1>'`. **Плюс:** сам пример в §6.3 передаёт строку (не путь), поэтому падения «file not found», отмеченного прошлым аудитом как побочное, здесь нет — только `AttributeError`.
  - `BankStatementResult` поля: `account_number, opening_balance, total_income, total_expense, closing_balance, calculated_closing_balance, is_balanced, operations` → `statement.total_inflow` = **`AttributeError`**; правильно `total_income`.
  - Документированный CSV-пример `date,amount,counterparty,purpose` разбирается, но даёт **0 операций / 0.0** (нет `direction` — положительная сумма трактуется как приход, но `parse_csv` принимает **строку**, а не путь; в примере корректно строка) — т.е. пример «с пользой» не работает как ожидает читатель.
  - Комментарий в примере обещает плейсхолдеры `[FIO_1], [INN_1], [PHONE_1]`, фактически `<PERSON_1>, <INN_1>, <PHONE_1>`.
- **Документ не отредактирован**, поэтому P0-рекомендация прошлого аудита («`scrub()` → `scrub_with_result().scrubbed_text`; `total_inflow` → `total_income`») **не выполнена**. Но и код не сломан — расхождение по-прежнему живёт только в (уже удалённом из архива) документе.

### (5) PUT vs POST для `/keys` — **нейтрально с точки зрения кода, документация всё равно неверна**
- Код: `company_ceo_and_api.py:2193 @router.post("/companies/{company_id}/keys", status_code=201)` + `:2214 @router.get(...)`. Метода PUT нет — и не появилось.
- Живой прогон на поднятом GUI: `PUT /api/baias/companies/my_startup/keys` → **405**; `POST …` → **201**. Ровно как обещает (неверно) инструкция §6.2.
- Документ из архива удалён, поэтому «в архиве» ошибки нет — но пользователь, у которого сохранён `.docx`, получит 405. В сокращённой `.docx v1.0` таблица REST API вырезана — ошибка исчезла вместе с целым разделом (не исправлением).

### (6) «Готово (100%)» — **формально исчезло из архива, содержательно осталось**
- В архиве строка «Готово (100%)» не встречается (документов, где она была, нет). В `.docx`-редакциях — **5 вхождений** (таблица §1: ядро ADC, `baias_core.py`, `quality_and_privacy.py`, 4 отдела, Общий CEO/API).
- Факт по коду (cross-check CODE_AUDIT / t1): отделы BAIAS **не подключены в живой путь**; `CEOAssistant.coordinate_task` (`company_ceo_and_api.py:1298-1340`) — заглушка: формирует строку `"Lead department 'X' prepared primary deliverable"` и сразу ставит задачу `COMPLETED`, вызовов — 0 во всём `src/` (только тест `tests/test_company_ceo_and_api.py:299`). Заявления о «полной готовности» остаются ложными в любой редакции, которая уйдёт пользователю.
- README в этом отношении честен (не заявляет готовность отделов — просто о них молчит).

### (7) Битые ссылки README — **не исправлено + добавилась одна критичная**
| Ссылка/путь | Где | Состояние |
|---|---|---|
| `docs/B2B_AGENT_RU.md` | README:143 | файла нет (404 ссылки) — как и раньше |
| `test-results/test-run-20261026.txt`, `company-loop-smoke-…`, `smoke-run-…` | README:153, STATUS_REPORT_RU.md:68 | каталога `test-results/` нет в архиве |
| `original-materials/tehnicheskoe_zadanie_ii_agenta_poisku_klientov.pdf` | README:87 (и команда README:90) | PDF нет в архиве (`find -name '*.pdf'` → пусто) |
| **`.env.example`** | README:38, INSTALL_LINUX_RU.md:24, SECURITY.md:14, docker-compose `env_file:[.env]` | **НОВОЕ: файл удалён из сборки** → шаг установки невыполним |
| `Dockerfile.executor` | INSTALL_LINUX_RU.md:44, SECURITY.md:27, ARCHITECTURE.md:38, `cli.py:83` | нет ни в старой, ни в новой сборке → `adc executor-build` всегда падает |
| `docs/GUI_RU.md`, `docs/INSTALL_LINUX_RU.md`, `docs/BACKUP_RESTORE_RU.md`, `docs/STATUS_REPORT_RU.md` | README:5,113,139; INSTALL:74,158,206; GUI_AUDIT:71 | живые |
| `ai-dev-company-mvp-0.2.zip` | START_HERE_RU.md:7,51,55 | сам архив не вложен (есть распакованная копия) |

### (8) Устаревшие STATUS_REPORT / GUI_AUDIT — **не тронуты, устарели сильнее**
- `STATUS_REPORT_RU.md`: заголовок «26 октября 2026», «0.4.2», «85 тестов». :43 «Веб-панель, аутентификация/RBAC — **НЕ РЕАЛИЗОВАНО**» — против реальности: `webapp.py` 1198 стр., `HTTPBasic` (webapp.py:425-441), 20 роутов `@app.*` + 10 роутов `/api/baias/*`. :68 ссылается на несуществующие `test-results/`.
- `GUI_AUDIT_RU.md`: :41 и :73 «единый полный `pytest` **нельзя объявить успешно завершённым**», «112 тестов группами» — против факта **185 passed одним прогоном** (два независимых прогона в `_raw/`). Дата 27 октября, 0.5.0.
- `ARCHITECTURE.md` :1 «0.4.2», :54 «no … web UI» — GUI есть. `SECURITY.md` :1 «0.4.2», :14 `.env.example` (удалён).
- Разрыв версий: README/ARCH/SECURITY/STATUS = «0.5.0/0.4.2», упаковка = «BAIAS Startup Platform v1.0», `src/ai_dev_company/__init__.py` = `0.3.0`, `pyproject.toml` = `0.5.0`.

### (9) Новые/изменённые документы — **нет ни одного**
- Добавлено документов: **0**. Изменено: **0** (все 9 `.md` + README + START_HERE побайтно идентичны, `cmp`).
- Удалено: `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md`, `.env.example`, `.env` (+ мусор `.pytest_cache/README.md`).
- Новый код `/api/baias/*` (10 маршрутов) и новый файл `omniroute_free.py` документацией **не покрыты** (0 упоминаний «baias» и «omniroute_free» в документах).

---

## 3. Проверка установочных сценариев (живой прогон, офлайн)

| Шаг документа | Команда/файл | Результат |
|---|---|---|
| README:29-41 «Быстрый запуск» | `pip install -e '.[all]'` | extras `dev/pdf/gui/all` есть в `pyproject.toml` — команда синтаксически верна; в **офлайн**-venv pip падает `BackendUnavailable: Cannot import 'setuptools.build_meta'` (нужен онлайн для `setuptools>=68`) — наблюдение про среду, не дефект сборки |
| README:38, INSTALL:24 | `cp .env.example .env` | **ЛОМАЕТСЯ**: файла нет в сборке → `cp: cannot stat`; следующая строка `chmod 600 .env` тоже |
| INSTALL:44 | «Сборка использует `Dockerfile.executor`» | файла нет → `adc executor-build` → `RuntimeError: …Dockerfile.executor not found` (cli.py:83-88) |
| README:46, INSTALL:38 | `adc setup` | работает только для OpenRouter; DeepSeek-ветки нет (`--provider` → exit 2) |
| INSTALL:49 | `adc models --limit 20` | **падает** без настроенного провайдера: `ModelRouterError: openrouter is disabled. Set ADC_OPENROUTER_ENABLED=true` (exit 1). В контексте §3 документа это после `adc setup` — ок; в README быстром старте отсутствует |
| INSTALL:53 | `adc setup --skip-build` | флаг есть (`--skip-build`) — команда корректна |
| README:47, INSTALL:48 | `adc doctor` / `adc doctor --no-network` | ok: JSON `{"ready": false, …}`, exit 1 при пустой конфигурации (совпадает с STATUS_REPORT:57) |
| README:72-80, INSTALL:98 | `adc develop … --spec ./requirements.md` | аргументы валидны; без настройки — честное «OpenRouter не настроен. Сначала выполни adc setup», exit 2, без traceback |
| INSTALL:23 | `pip install -e '.[all]'` | см. выше |
| INSTALL:155, BACKUP_RESTORE | `adc backup --output ./backups/t.sqlite3` | ok: `{"integrity":"ok"}`, таблицы `projects, tasks, approvals, events, spend, …` — SQL-сниппет проверки копии в BACKUP_RESTORE_RU.md:23-33 работает |
| INSTALL:181 | `docker compose --profile test run --build --rm tests` | не проверялось (нет Docker); compose-профили `manual`/`test` существуют, но `adc`-сервис требует `.env` (`env_file: [.env]`) — которого в архиве нет |

**Вывод по установке:** пакет ставится и CLI работает, но **документированный «быстрый запуск» из README обрывается на третьей команде** из-за удалённого `.env.example`; сборка executor'а документирована файлом, которого нет; прямой DeepSeek-путь из инструкции не существует.

---

## 4. Живая проверка REST API `/api/baias/*` (по примеру инструкции §6.2)

Поднят реальный uvicorn (`create_app(host="127.0.0.1")`, порт 8799, `ADC_DATA_DIR` во временном каталоге):

```
GET  /api/baias/modes                       → 200, 4 режима A/B/C/D
POST /api/baias/companies (пример curl)     → 201 ✔
POST /api/baias/pricing/quote (пример curl) → 200: gross 3240.00, скидка 30%, итого 2268.00 ✔
POST /api/baias/companies/{id}/tasks        → 201 (lead=finance, participants=[accounting]) ✔
POST /api/baias/companies/{id}/assistant-cycle → 200 ✔
PUT  /api/baias/companies/{id}/keys         → 405 ✘ (инструкция обещает PUT)
POST /api/baias/companies/{id}/keys         → 201 ✔ (реальный метод)
```
- Формулы и payload'ы примеров инструкции **верны** (как и в прошлом аудите), кроме метода `/keys`.
- **Ни один документ сборки не упоминает эти эндпоинты** — для читателя архива API не существует вовсе.

---

## 5. Утверждения документов против кода (сводно)

| # | Документ | Утверждение | Факт |
|---|---|---|---|
| D-01 | README:1,8,137 / все docs | продукт = «AI Dev Company 0.5.0», «веб-панель не реализована» | в сборке BAIAS-слой + полноценный GUI; 0 упоминаний BAIAS/DeepSeek |
| D-02 | README:38, INSTALL:24 | `cp .env.example .env` | файл удалён из сборки |
| D-03 | README:143 | `docs/B2B_AGENT_RU.md` | нет файла |
| D-04 | README:153, STATUS:68 | `test-results/*.txt` | нет каталога |
| D-05 | README:87,90 | `original-materials/…pdf` | PDF нет |
| D-06 | INSTALL:44, SECURITY:27, ARCH:38 | `Dockerfile.executor` | нет файла; `adc executor-build` падает |
| D-07 | INSTALL:49 | `adc models --limit 20` | падает без настроенного провайдера (exit 1) |
| D-08 | INSTALL/ARCH/SECURITY | 0 упоминаний BAIAS/`/api/baias` | API есть, 0 упоминаний |
| D-09 | ARCHITECTURE:1,54; SECURITY:1 | версия 0.4.2, «no web UI» | 0.5.0 + GUI |
| D-10 | STATUS_REPORT:43 | «веб-панель, аутентификация/RBAC — НЕ РЕАЛИЗОВАНО» | webapp.py 1198 стр., HTTP Basic, 30 роутов |
| D-11 | STATUS_REPORT:14,52 | «85 тестов» | 185 passed |
| D-12 | GUI_AUDIT:41,49,73 | «112», «единый pytest нельзя объявить успешным» | 185 passed одним прогоном |
| D-13 | *(удалённый документ / .docx)* | 5× «Готово (100%)» | `coordinate_task` — заглушка, отделы вне живого пути (CODE_AUDIT) |
| D-14 | *(удалённый / .docx)* | `adc setup --provider deepseek` | флаг удалён → exit 2 |
| D-15 | *(удалённый / .docx)* | `test_deepseek_live.py`, преднастроенный `.env`, провайдер `deepseek`, «переключение на DeepSeek API в настройках» | нет скрипта, нет `.env`, `router.py:48` только openrouter/omniroute, GUI-селектор index.html:92 — 2 опции |
| D-16 | *(удалённый / .docx)* | `scrub().scrubbed_text`, `total_inflow` | tuple / нет поля → AttributeError |
| D-17 | *(удалённый / .docx)* | СНИЛС/карты/паспорта в PIIScrubber, ICE/RICE, ОКВЭД, ГОСТ 34/IEEE 830, календарь ФНС 2026 | 0 совпадений в коде |
| D-18 | GUI_RU:60, GUI_AUDIT:21 | «проверка Origin для изменяющих запросов» | реализовано (webapp.py:437-441), но отклонение отдаёт **500**, а не 403 (middleware перехватывает `HTTPException`); данные не меняются |
| D-19 | README:5 vs 137 | GUI есть / «веб-панель не реализована» | внутреннее противоречие |
| D-20 | START_HERE_RU:7 | `ai-dev-company-mvp-0.2.zip` | архив не вложен (есть распакованная копия) — корректно помечен как исторический |

---

## 6. Оценка каждого документа (0–10)

| Документ | 10-балл. | Обоснование |
|---|---:|---|
| `README.md` | **4/10** (было 5) | Точен по ADC-процессам (budget/approvals/recover/worktrees — команды сверены: `--parallel-workers`, `--max-retries`, `budget-reconcile`, `recover` существуют). Но: 0 упоминаний BAIAS/DeepSeek; `cp .env.example .env` ссылается на удалённый файл; 3 битые ссылки (+ PDF) и `test-results/`; внутреннее противоречие про GUI; `Dockerfile.executor` отсутствует, хотя `adc setup` его собирает. Минус балл за новую поломку установки. |
| `docs/INSTALL_LINUX_RU.md` | **6/10** (было 8) | Структура отличная, команды CLI в основном верны (backup/restore/doctor/task-resolve/recover проверены), Linux-специфика корректна. Падения: `.env.example` нет (шаг §2 не выполняется), `Dockerfile.executor` нет (§3.4), `adc models` падает без конфигурации (§3), 0 упоминаний BAIAS/`/api/baias`. |
| `docs/GUI_RU.md` | **8/10** (было 8) | Самая точная: `adc gui`/`adc-gui`, loopback 8765, `ADC_GUI_PASSWORD`/`ADC_GUI_USERNAME` (webapp.py:430), CSP/X-Frame (webapp.py:481-483), PDF 20 MiB, «Требуется OCR», кооперативная остановка — всё подтверждено. Единственная неточность: Origin-отказ отдаётся 500. |
| `docs/BACKUP_RESTORE_RU.md` | **8/10** (было 8) | `adc backup --output`, «не перезаписывает существующий файл», integrity_check — проверено живьём; SQL-сниппет работает. |
| `docs/ARCHITECTURE.md` | **6/10** (было 6) | Аккуратно описывает ядро ADC (сверено с orchestrator/router/proxy), но помечен «0.4.2», отрицает GUI, не упоминает BAIAS-слой, ссылается на несуществующий `Dockerfile.executor`. |
| `docs/SECURITY.md` | **6/10** (было 6) | Сильные и верные разделы про Docker-изоляцию/approvals/proxy; «0.4.2», `.env.example` удалён, `/api/baias/*` и BAIAS-ключи (`ClientKeyVault`) не упомянуты. |
| `docs/STATUS_REPORT_RU.md` | **2/10** (было 3) | Устарел на две версии: 0.4.2, 85 тестов, «веб-панель НЕ РЕАЛИЗОВАНА» (обратное верно), ссылки на `test-results/` отсутствуют. Единственное светлое — честный список «что не проверено». |
| `docs/GUI_AUDIT_RU.md` | **3/10** (было 4) | Исторический отчёт 27.10, 0.5.0; утверждение «единый pytest нельзя объявить успешным» прямо опровергнуто двумя прогонами (185 passed). |
| `examples/first_live_project_spec.md` | **9/10** | Корректное самоограниченное smoke-ТЗ (stdlib, SQLite, `ADC_NOTES_DB`, unittest, без сети), согласовано с GUI/INSTALL. |
| `examples/b2b-client-finder-spec.md` | **7/10** | Честно помечен как извлечённый из PDF текст, с просьбой сверить с оригиналом; исходный PDF в архив не положен → 7. |
| `original-materials/START_HERE_RU.md` | **6/10** (было 7) | Корректно помечен «историческое», описывает mvp 0.2; ссылается на `ai-dev-company-mvp-0.2.zip`, которого нет; не знает о BAIAS. |
| *(вне архива)* `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md` / оба `.docx` | **4/10** (было 6) | Как документ по ADC-в-общем — структура и часть команд верны; но против **этого** архива неверно почти всё: 188→185, 5×«Готово (100%)», DeepSeek-путь, `--provider`, `test_deepseek_live.py`, `.env`, PUT `/keys`, `scrub()`, `total_inflow`, СНИЛС/ICE/ОКВЭД/ГОСТ/ФНС-2026. Не входит в поставку → пользователь архива её не получит. |

---

## 7. Общая оценка документации: **3.0 / 10**

| Критерий | 10-балл. | Обоснование |
|---|---:|---|
| Полнота и релевантность продукту | 2 | 0 упоминаний BAIAS/DeepSeek в 9 документах; новый API `/api/baias/*` не описан; единственная BAIAS-инструкция удалена из архива |
| Точность команд установки | 4 | `cp .env.example .env` → файла нет; `Dockerfile.executor` → нет; `--provider deepseek` → exit 2; `adc models` без конфигурации падает; остальное (setup/doctor/develop/backup/restore/recover/task-resolve) верно |
| Точность примеров кода | 4 | Python-примеры с ошибками (tuple/`total_inflow`) сохранились только вне архива; curl-примеры верны, кроме `PUT /keys` |
| Свежесть версий | 2 | README/ARCH/SECURITY/STATUS = 0.4.2/0.5.0, `__init__` = 0.3.0, упаковка = v1.0; 2 документа прямо опровергнуты тестами |
| Честность о готовности | 3 | README честен по ADC, но молчит о BAIAS; «Готово (100%)» и «188 (0 failed)» вне архива остаются ложными для получателя |
| Ссылки и артефакты | 2 | 1 неверный файл-ссылка (B2B), отсутствуют `test-results/`, PDF, `Dockerfile.executor`, `.env.example`; живы 11 внутренних ссылок docs↔docs |
| Полнота для новичка | 4 | INSTALL хорошо структурирован по ADC, но не о BAIAS; нет quickstart, который доходит до работающего `adc gui` + `/api/baias/modes` |
| **Итого (равновесное среднее)** | **3.0** | Прошлый аудит: **5.0/10** |

Почему ниже прошлого, хотя кода-то изменилось мало: из архива исчезли единственная русскоязычная инструкция пользователя и шаблон `.env`, на который ссылаются два документа; при этом ни один документ не был обновлён, чтобы отразить фактическую сборку. Документация стала меньше, но не точнее.

---

## 8. Новые находки этого аудита (для сводного отчёта)

| ID | Severity | Проблема | Требуемое исправление |
|---|---|---|---|
| **DOC-01** | **high** | `.env.example` удалён, но `README:38` и `INSTALL_LINUX_RU.md:24` предписывают `cp .env.example .env`; `SECURITY.md:14` ссылается на него же; `docker-compose.yml` требует `.env` | Вернуть `.env.example` (без DEEPSEEK/`--provider`, с `ADC_ROUTER_PROVIDER=openrouter|omniroute`) либо обновить 3 документа и compose |
| **DOC-02** | **high** | README и все `docs/` побайтно идентичны старой сборке: 0 упоминаний BAIAS/DeepSeek, 0 упоминаний `/api/baias/*` (10 маршрутов, ~2300 стр. кода) | Переписать README под v1.0: BAIAS-слой, `/api/baias/*`, примеры, версии; добавить `docs/BAIAS_API_RU.md` |
| **DOC-03** | **high** | `ИНСТРУКЦИЯ_BAIAS…md` удалена из архива; в Загрузках только `.docx`, описывающие несуществующую DeepSeek-сборку (DeepSeek-провайдер, `.env`, `test_deepseek_live.py`, `--provider`, 188 тестов) | Либо вернуть переписанную инструкцию (только openrouter/omniroute, 185 тестов), либо не поставлять `.docx` |
| **DOC-04** | **high** | `Dockerfile.executor` упоминается 4 документами и обязателен для `adc executor-build`/`adc setup`, но файла нет ни в одной сборке | Добавить `Dockerfile.executor` в архив или честно задокументировать «недоступно» |
| **DOC-05** | medium | Битые ссылки: `docs/B2B_AGENT_RU.md` (README:143), `test-results/*.txt` (README:153, STATUS:68), `original-materials/*.pdf` (README:87/90), `ai-dev-company-mvp-0.2.zip` (START_HERE) | Убрать ссылки или добавить файлы/каталоги |
| **DOC-06** | medium | Устаревшие STATUS_REPORT_RU.md (0.4.2, 85 тестов, «веб-панель не реализована») и GUI_AUDIT_RU.md (112 тестов, «единый pytest нельзя объявить успешным»), ARCHITECTURE/SECURITY «0.4.2» | Актуализировать/пометь «историческое (v0.4.2)», перенести в `docs/archive/` |
| **DOC-07** | medium | README:137 «веб-панель не реализована» против README:5 + реального GUI/HTTP Basic | Удалить противоречие |
| **DOC-08** | medium | `adc setup --provider deepseek` → exit 2 (argparse); `test_deepseek_live.py`/DeepSeek-путь в `.docx` не существуют; `router.py:48` (только openrouter/omniroute) | Убрать DeepSeek из `.docx`; документировать только OpenRouter/OmniRoute |
| **DOC-09** | medium | Примеры в `.docx`: `scrub().scrubbed_text` → AttributeError, `total_inflow` → AttributeError, плейсхолдеры `[FIO_1]` вместо `<PERSON_1>`, `PUT /keys` → 405 | `scrub_with_result().scrubbed_text`, `total_income`, `POST /keys` |
| **DOC-10** | low | README:49/INSTALL:49 `adc models --limit 20` падает без настроенного провайдера; нет явного «после `adc setup`» | Уточнить порядок шагов |
| **DOC-11** | low | «Проверка Origin» (GUI_RU:60, GUI_AUDIT:21) отдаёт 500 вместо 403 (middleware глотает `HTTPException`) | Вывести 403 из middleware (исправление в коде — вне scope этого аудита) |
| **DOC-12** | low | Расхождение версий: `__init__.__version__ = "0.3.0"` при `pyproject` 0.5.0 и упаковке v1.0 | Свести к одной версии |
| **DOC-13** | low | `examples/b2b-client-finder-spec.md` ссылается на извлечение из PDF, но PDF в архиве нет | Приложить PDF или пометить источник ссылкой |

---

## 9. Что стало лучше / хуже относительно прошлой сборки

**Лучше:**
- `.env` с шаблонными значениями удалён из поставки (гигиена; прошлый DOCS-аудит отмечал `.env` как риск).
- Мёртвый флаг `--provider` удалён из argparse — код больше не делает вид, что поддерживает DeepSeek (хотя документация об этом не знает).
- Мусор `.pytest_cache/README.md` убран.
- Все внутренние перекрёстные ссылки `docs↔docs` (11) живые; `adc backup/restore/doctor/recover/task-resolve` проверены и совпадают с документацией.

**Хуже:**
- Новая, ранее отсутствовавшая поломка установки: `cp .env.example .env` в README и INSTALL.
- Единственная пользовательская инструкция (BAIAS v1.0, 224 стр.) отсутствует в архиве.
- Документация стала пропорционально ещё меньше описывать продукт: 5 BAIAS-модулей (`baias_core.py`, `company_ceo_and_api.py`, `departments_fin_acc.py`, `departments_dev_it.py`, `quality_and_privacy.py`) — **8 042 из 13 133 строк `src` (61%)** — не упоминаются ни в одном документе сборки (покрытие 0%).

---

## 10. Рекомендации (по приоритету)

**P0 — восстановить работоспособность документированной установки**
1. Вернуть `.env.example` (без `DEEPSEEK_*`, с `ADC_ROUTER_PROVIDER=openrouter`, `ADC_FREE_ONLY=`, бюджетами, `ADC_DATA_DIR`, `ADC_WORKSPACE_DIR`) — закрывает DOC-01.
2. Добавить в архив `Dockerfile.executor` **или** прямо в INSTALL/ARCH/SECURITY написать «executor-образ в поставке отсутствует; `adc setup` требует `--skip-build`, `adc executor-build` недоступен» — DOC-04.

**P0 — сделать документацию про BAIAS v1.0**
3. Переписать `README.md`: BAIAS Startup Platform v1.0 поверх ADC 0.5.0, схема «BAIAS-слой ↔ ADC-оркестратор», quickstart `pip install -e '.[gui]'` → `adc gui` → `GET /api/baias/modes`, примеры `POST /companies`, `/tasks`, `/pricing/quote` (проверены в §4) — DOC-02, DOC-07.
4. Добавить `docs/BAIAS_API_RU.md` с реальными 10 маршрутами и методами (`POST` для `/keys`) — DOC-02, DOC-09.

**P1 — устранить разрыв версий и честность**
5. `STATUS_REPORT_RU.md`/`GUI_AUDIT_RU.md` переписать под 185 тестов или перенести в `docs/archive/` с заголовком «историческое»; в ARCHITECTURE/SECURITY поднять версию и добавить `/api/baias/*` в модель угроз — DOC-06.
6. Не поставлять `.docx`-инструкции в текущем виде; новая редакция — только openrouter/omniroute, `scrub_with_result().scrubbed_text`, `total_income`, `POST /keys`, без «Готово (100%)», без DeepSeek — DOC-03, DOC-08, DOC-09.

**P2 — мелочи**
7. Убрать/починить `docs/B2B_AGENT_RU.md`, `test-results/`, PDF-ссылку; выровнять `__version__`; уточнить порядок `adc setup` → `adc models`; поправить Origin-код ответа; закрыть вопрос происхождения примеров в `examples/b2b-client-finder-spec.md`.

---

## 11. Ограничения этого аудита

- Docker не запускался (`docker compose --profile test …` не проверен); живые вызовы OpenRouter/OpenCode/DeepSeek не выполнялись (нет ключей/Docker).
- `.docx` разбирался как OOXML (`unzip word/document.xml` + strip tags) для сверки содержимого; встроенные в docx шрифты/форматирование не оценивались.
- `pip install -e` в офлайн-venv упирается в отсутствие `setuptools` (среда без сети); вердикт по `pyproject.toml` extras получен статически.
- `adc restore` (деструктивно) не запускался — проверены только аргументы.
- Кодовые находки (заглушка `coordinate_task`, Origin 500, `__version__`) приведены как контекст для оценки документов, их исправление — вне scope t5.
