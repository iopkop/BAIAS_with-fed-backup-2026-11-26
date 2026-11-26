Аудит документации BAIAS v1.0 DeepSeek Edition выполнен. ВАЖНО: у docs-auditor нет write-tool, поэтому файл audit/DOCS_AUDIT.md я создать не смог — полный текст ниже готов к записи капитаном как есть (как уже было с CODE_AUDIT.md).

БЛОКЕР-МИСМАТЧ (главный вывод): сборка — это BAIAS-надстройка на ADC 0.5.0, но документация расходится принципиально. (1) README.md вообще не упоминает BAIAS/DeepSeek (0 упоминаний, заголовок «AI Dev Company — 0.5.0»), тогда как ИНСТРУКЦИЯ_BAIAS… обещает «BAIAS v1.0»; (2) STATUS_REPORT_RU.md версии 0.4.2, «85 тестов», «веб-панель НЕ РЕАЛИЗОВАНА» — фактически 188 тестов и полноценный GUI; (3) ARCHITECTURE.md/SECURITY.md озаглавлены «0.4.2» — устарели.

ТАБЛИЦА ДОКУМЕНТ → НАЗНАЧЕНИЕ → ПРОБЛЕМЫ → ОЦЕНКА:
• README.md (152 стр., 24KB) — вход для разработчика ADC. ПРОБЛЕМЫ: 0 упоминаний BAIAS/DeepSeek проdicted продукта; ссылка на `docs/B2B_AGENT_RU.md` → ФАЙЛ НЕ СУЩЕСТВУЕТ (404); ссылки на `test-results/*.txt` → каталога НЕТ в архиве; внутри документа противоречие — стр.5 рекламирует GUI `adc gui`, стр.137 утверждает «веб-панель не реализована»; стр.10 требует Docker, но BAIAS-часть работает без него. ОЦЕНКА 5/10.
• ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md (224 стр.) — по сути ЕДИНСТВЕННАЯ точка входа для конечного пользователя. Сильные стороны: верная команда `pip install -e ".[gui,dev]"` (сверено с pyproject.toml: extras gui+dev реальны), `adc gui`/`adc-gui` работают (entry_points: cli:main, webapp:main), правильный `.env` DeepSeek, правильный скрипт `scripts/test_deepseek_live.py`. ОЦЕНКА 6/10.
• docs/INSTALL_LINUX_RU.md (222 стр.) — Linux-инсталляция, качественная и аккуратная. ОЦЕНКА 8/10.
• docs/STATUS_REPORT_RU.md (93 стр.) — исторический отчёт о 0.4.2. ОЦЕНКА 3/10 (устарел на 2 версии).
• docs/GUI_RU.md (71 стр.) — интерфейс GUI. ОЦЕНКА 8/10.
• docs/ARCHITECTURE.md (55 стр.) — 0.4.2, без BAIAS. ОЦЕНКА 6/10.
• docs/SECURITY.md (38 стр.) — 0.4.2. ОЦЕНКА 6/10.
• docs/BACKUP_RESTORE_RU.md (42 стр.) — команды `adc backup/restore --confirm` сверены с cli.py:517-521, верны. ОЦЕНКА 8/10.
• docs/GUI_AUDIT_RU.md (72 стр.) — 0.5.0, тоже устарел: «112 тестов группами, единый pytest нельзя объявить успешным» — факт 188 passed одним прогоном. ОЦЕНКА 4/10.
• original-materials/START_HERE_RU.md (54 стр.) — исторический transfer pack, корректно помечен как исходный. ОЦЕНКА 7/10.

КОМАНДЫ, КОТОРЫЕ НЕ РАБОТАЮТ / НЕ ПРОВЕРЕНЫ (сверено с cli.py):
1) БЛОКЕР: `adc setup --provider deepseek --skip-build` (ИНСТРУКЦИЯ стр.100) — флаг `--provider` ОБЪЯВЛЕН в cli.py:525, но НИ РАЗУ НЕ ПРОЧИТАН ни в `_setup_command` (131-206), ни где-либо (grep `args.provider` = 0 совпадений). `_setup_command` всегда требует OpenRouter-каталог (`router.available_models()` + `router.validate_api_key()`), а ключ сохраняет в `OPENROUTER_API_KEY` и `ADC_OPENROUTER_BASE_URL=https://openrouter.ai/api/v1` (cli.py:180-190), то есть для DeepSeek-ключа мастер провалится на валидации каталога, так как `settings` берутся из старого `.env` → setup «не работает для DeepSeek». Утверждение ИНСТРУКЦИИ стр.97-103 о «списке моделей DeepSeek 1. deepseek-chat, 2. deepseek-reasoner» и «ключ с правами 0600» — выдумано.
2) `adc setup --skip-build` для OpenRouter работает корректно (validator + top-20).
3) `python scripts/test_deepseek_live.py` — работает, но при отсутствии ключа печатает «ИТОГ: Прямое подключение DeepSeek API и ядро BAIAS полностью готовы к работе!» с exit 0 (script:95) — ложный положительный результат, хотя live-тест пропущен. ИНСТРУКЦИЯ стр.5 объявляет этот скрипт «сквозной проверкой», что завышает доверие.
4) `PUT /api/baias/companies/{id}/keys` (ИНСТРУКЦИЯ стр.179) — НЕТ такого метода; фактически `@router.post(..., status_code=201)` (company_ceo_and_api.py:2193). Команда вернёт 405.
5) `adc` без аргументов: `--version` не существует (`adc --version` → exit 2, «required: command»), README этого и не обещает — ок.
6) `python scripts/smoke_gui.py --help` — argparse отсутствует, аргумент игнорируется (мелко).
7) `docker compose --profile test run --build --rm tests` (INSTALL §8) — НЕ проверено (нет Docker); compose-сервисы `adc`(profile manual)/`tests`(profile test) существуют, но `docker-compose.yml: adc` требует `.env`.

ВЫДУМАННЫЕ / НЕСООТВЕТСТВУЮЩИЕ КОДУ УТВЕРЖДЕНИЯ (ИНСТРУКЦИЯ, стр.14):
8) «календарь ФНС 2026» — в `build_tax_calendar_and_draft` (departments_fin_acc.py:811-913) нет календаря по датам 2026: все даты вычисляются как `f"{period}-25"` и `f"{period}-28"` для любых лет; никакой отдельный календарь ФНС-2026 не зашит. Функция реальна (ЕПН/УСН/ОСНО/PATENT расчёты есть).
9) «гипотезы ICE/RICE» — grep по departments_dev_it.py: `ICE|RICE` = 0 совпадений. Не реализовано.
10) «ОКВЭД» — 0 совпадений в departments_dev_it.py (только «типовые ниши» `STARTUP_NICHE_CATALOG`). Не реализовано.
11) «ТЗ по ГОСТ 34 / IEEE 830» — строки «ГОСТ|IEEE|830» отсутствуют в departments_dev_it.py. Не реализовано.
12) PIIScrubber «ИНН, СНИЛС, паспорта, счета, телефоны, email, карты, ФИО» — по коду (quality_and_privacy.py:29-163) фактически только ИНН, ФИО (router по отчеству), счета (40702/40802/40817/30101), телефоны, email. СНИЛС, паспорта, банковские карты — НЕ поддерживаются. Завышение.
13) «Готово (100%)» для 4 отделов противоречит CODE_AUDIT (C-01/C-02/C-06): отделы не подключены в живой путь, `coordinate_task` — заглушка. Это прямая ложь про готовность.
14) «188 автоматических тестов (0 failed)» — ПОДТВЕРЖДЕНО (TEST_AUDIT §0: 188 passed, воспроизведено 4×). Достоверно.
15) «`deepseek-reasoner` (R1) / `deepseek-chat` (V3)» — daepseek_direct.py:14-29 верно, цены $0.27/$1.10 и $0.55/$2.19 совпадают с кодом.

СВЕРКА ЗАЯВЛЕННЫХ ВОЗМОЖНОСТЕЙ С КОДОМ (ИНСТРУКЦИЯ §6.2, пример curl):
• REST API `/api/baias/*` — реально подключён в `webapp.py:474-476` через `create_baias_router()`; перечисленные методы реальны, кроме `PUT …/keys` (см. п.4).
• Пример `curl` из ИНСТРУКЦИИ стр.189-196 (создание компании `A` + расчёт `pricing` на 6 мес.) — совпадает с моделями `CreateCompanyRequest` (2034-2044) и `PricingQuoteRequest` (2084-2093): поля `company_id`, `name`, `mode`, `initial_facts`, `departments`, `billing_months`, `use_client_key` — ВСЕ есть. Команды синтаксически корректны.
• `curl … /api/baias/pricing/quote` — расчёт работает (calculate_subscription_quote, company_ceo_and_api.py:1908-2031: скидка 15%/10% по числу отделов, 5/10/20% по периоду, 5% BYOK, 10% промокод, cap 40%).
• ИНСТРУКЦИЯ §6.3 пример Python: `scrubber.scrub(...)` возвращает `tuple[str, dict]`, а НЕ объект с `.scrubbed_text` (ИНСТРУКЦИЯ стр.210-211) — **заявленный код из инструкции не сработает** (`AttributeError`); правильно `scrubber.scrub_with_result(text).scrubbed_text`.
• ИНСТРУКЦИЯ §6.3 пример `parser.parse_csv(...)` затем `print(statement.total_inflow, statement.closing_balance)` — **AttributeError**: `BankStatementResult` (quality_and_privacy.py:912-922) имеет `total_income`, `total_expense`, `closing_balance`; поля `total_inflow` НЕТ.
• ИНСТРУКЦИЯ §6.3 пример CSV `"date,amount,counterparty,purpose\n..."` — parse_csv (quality_and_privacy.py:1106-1121) колонку `counterparty` и `amount` понимает, но `direction` отсутствует → упадёт или определит направление по умолчанию; частично работает.
• ИНСТРУКЦИЯ §6.1 описывает «Раздел «Настройки» (кнопки), «Создать проект», «✦ Запустить анализ AI CEO», «✓ Утвердить план и создать задачи» — всё это РЕАЛЬНО есть (web/index.html:89-124, app.js:186,208).
• README §«Быстрый запуск»: `sudo apt install python3 python3-venv python3-pip git` — верно, НО не ставит Docker, а следом `adc setup` без Docker может провалиться (README стр.50 сам это признаёт — противоречие самому себе).

ПРОТИВОРЕЧИЯ МЕЖДУ ДОКУМЕНТАМИ:
A) README (стр.1) «AI Dev Company — 0.5.0» vs ИНСТРУКЦИЯ (стр.1) «BAIAS v1.0». Один и тот же архив — два разных product name. Пользователь не знает, «что» он установил.
B) README стр.5 «Запустите `adc gui`» vs README стр.137 «веб-панель НЕ реализована» — противоречие внутри файла.
C) STATUS_REPORT «85 тестов (0.4.2)» / GUI_AUDIT «112 тестов группами» vs фактически 188 passed одним прогоном / ИНСТРУКЦИЯ «188 тестов».
D) STATUS_REPORT «веб-панель, аутентификация/RBAC — НЕ РЕАЛИЗОВАНО» vs факт webapp.py 1210 строк + HTTP Basic (ADC_GUI_PASSWORD, webapp.py:423-442).
E) INSTALL (222 стр.) — целиком про ADC; BAIAS-эндпоинты `/api/baias/*` не упоминаются вообще (0 совпадений «baias»/«BAIAS»). Пользователь, прочитав INSTALL, не узнает о существовании BAIAS.
F) SECURITY.md/ARCHITECTURE.md (0.4.2) не упоминают `/api/baias` — при этом `/api/baias/*` не защищён отдельным auth (S-06b из SECURITY_AUDIT): документация безопасности «пропускает» новую атакуемую поверхность.

ОЦЕНКА README КАК ЕДИНСТВЕННОЙ ТОЧКИ ВХОДА ДЛЯ НОВИЧКА: 3/10. Причины: (1) не описывает BAIAS/DeepSeek — реальный продукт; (2) содержит 2 битые ссылки (docs/B2B_AGENT_RU.md, test-results/*.txt); (3) внутреннее противоречие про GUI; (4) требует Docker для первого запуска, хотя BAIAS работает без него; (5) статус «0.5.0» ≠ «BAIAS v1.0» упаковки.

ОБЩАЯ ОЦЕНКА ДОКУМЕНТАЦИИ BAIAS v1.0 DeepSeek Edition: 5.0/10. Разбивка: точность команд 5/10 (1 явно неработающая `adc setup --provider deepseek`, 1 неверный HTTP-метод `PUT`, 3 примера Python-кода с ошибками), свежесть 3/10 (4 документа из 10 — версия 0.4.2), полнота для новичка 5/10 (INSTALL структурирован, но не про BAIAS), честность о готовности 4/10 («Готово (100%)» и «полностью готовы к работе!» при недоказанном живом контуре), битые ссылки 2/10.

6 РЕКОМЕНДАЦИЙ (по приоритету):
P0 — сделать README единственной точкой входа: переписать под BAIAS v1.0 + DeepSeek, убрать 0.4.2-материалы (или перенести в docs/archive/), убрать противоречие про GUI.
P0 — либо реализовать `--provider` в `_setup_command` (DeepSeek-ветка с `/models` + запись `DEEPSEEK_API_KEY`), либо убрать флаг из argparse и исправить ИНСТРУКЦИЮ строки 100-107.
P0 — исправить в ИНСТРУКЦИИ: `PUT` → `POST …/keys`; `scrub()` → `scrub_with_result().scrubbed_text`; `total_inflow` → `total_income`.
P1 — удалить/пометить «Готово (100%)» по отделам: отделы не подключены в живой путь (CODE_AUDIT C-01/C-02).
P1 — исправить ICE/RICE, ОКВЭД, ГОСТ 34/IEEE 830, СНИЛС/паспорт/карты в §1 ИНСТРУКЦИИ — либо реализовать, либо убрать из перечня.
P2 — починить `scripts/test_deepseek_live.py`: при отсутствии ключа `LIVE=SKIPPED`, exit ≠ 0 по флагу; восстановить `test-results/` или убрать ссылки; исправить 2 битые ссылки в README.

ОГРАНИЧЕНИЯ АУДИТА: read/glob/grep-only; Docker/opencode/DeepSeek live-вызовы не выполнялись (нет ключа/Docker); `pip install` не запускался; audit/DOCS_AUDIT.md НЕ записан (нет write-tool). Источники: сверка pyproject.toml, cli.py (add_parser 35 команд), webapp.py (все 20 роутов), company_ceo_and_api.py (10 роутов /api/baias, 2302 стр.), quality_and_privacy.py, departments_*.py, deepseek_direct.py, config.py; raw-артефакты _raw/python-version.txt, pytest-run.txt (188 passed), packaging.txt, wc-lines.txt; cross-check CODE_AUDIT.md, TEST_AUDIT.md, SECURITY_AUDIT.md.