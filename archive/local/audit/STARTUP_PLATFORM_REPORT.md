# BAIAS Startup Platform v1.0 — итоговый отчёт повторного аудита

**Объект:** `~/Загрузки/BAIAS_Startup_Platform_v1.0.zip` → `audit/startup-platform/baias-platform` (92 файла, 1 182 184 B, 20 983 строки, sha256 zip `43a15ed0…1397b4`).
**Сравнение:** с прошлой сборкой `audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition` (173 файла) и с прошлым аудитом (`audit/CODE_AUDIT.md`, `SECURITY_AUDIT.md`, `TEST_AUDIT.md`, `DOCS_AUDIT.md`).
**Состав команды:** t1 инвентарь (`STARTUP_INVENTORY.md`), t2 код (`STARTUP_CODE_AUDIT.md`), t3 безопасность (`STARTUP_SECURITY_AUDIT.md`), t4 тесты (`STARTUP_TEST_AUDIT.md`), t5 документация (`STARTUP_DOCS_AUDIT.md`); сборка итога — t6.
**Дата:** 2026-11-05.

---

## 1. Что это и как проверялось

### 1.1 Что лежит в архиве

Один пакет `baias-platform`: Python-оркестратор ADC v0.5.0 (`src/ai_dev_company`, 27 модулей, 13 111 строк) плюс слой «BAIAS Startup Platform v1.0» (`baias_core.py` 1 653, `company_ceo_and_api.py` 2 303, `departments_dev_it.py` 1 860, `departments_fin_acc.py` 914, `quality_and_privacy.py` 1 317 строк), веб-сервер FastAPI (`webapp.py` 1 199 + `web/`), 18 тест-файлов (4 631 строка), 3 скрипта, 7 документов `docs/` (593 строки), README (152 строки), примеры, вложенная историческая папка `original-materials/` и собранный `src/ai_dev_company.egg-info/`.

### 1.2 Как проверялось — реально выполненные действия

| Акт | Инструмент/команда | Результат |
|---|---|---|
| Полная инвентаризация и побайтовая сверка со старой сборкой | `find`, `stat`, `wc`, `comm`, `cmp -s` по всем 92 файлам | 92 vs 173 файла; 7 изменённых, 85 идентичных, 0 добавленных (t1) |
| Построчный diff 7 изменённых файлов | `diff -u` → `audit/_raw/inventory/diffs/*.diff` | откат DeepSeek-подсистемы (t1) |
| Проверка битых импортов | AST-обход 27 модулей + `importlib` всех 26 подмодулей | 26 OK / 0 failed (t1) |
| Полный прогон тестов | `PYTHONPATH=src python -m pytest -q -p no:cacheprovider` | **185 passed, 14 subtests, exit 0** (t1, t4) |
| **Реальный прогон ×7 в разных условиях** | `env -i`, без `PYTHONPATH`, по файлам | все exit 0, каждый файл в сумме даёт 185 (t4) |
| Компиляция и smoke CLI/GUI | `compileall -q src scripts`; `scripts/smoke_cli.py`; `scripts/smoke_gui.py` | exit 0; `SMOKE RESULT=PASS`; 2×PASS на живом uvicorn (t4) |
| Живой REST API `/api/baias/*` | uvicorn на 127.0.0.1:8799, реальные curl-эквиваленты | 200/201 по 4 маршрутам, `PUT /keys` → 405 (t5) |
| Живые репродукции кода | демо-цикл CEO, `ADC_ROUTER_PROVIDER=deepseek adc budget`, `adc setup --provider …` | выдуманные метрики, ValueError, exit 2 (t2, t5) |
| Секьюрити-пробы | Origin-guard, key vault, base_url, права `.env` | G-01…G-06, воспроизведены (t3) |
| Установочные шаги | `pip install`, `cp .env.example .env`, `adc setup`, `adc doctor`, `adc backup` | установка ломается на 3-й команде (t5) |

**Что НЕ запускалось (и почему):** живые вызовы OpenRouter/OmniRoute (нет ключей, чужие бюджеты), `docker build`/`docker run` (нет Docker CLI и файла `Dockerfile.executor`), реальный `opencode run` (нет исполняемого файла). Эти части проверены чтением кода и конфигурации, что указано в соответствующих отчётах.

---

## 2. Качественная оценка по шести осям

| Ось | Вес | Балл | Обоснование (источник) |
|---|---:|---:|---|
| **Архитектура** | 20 % | **3.0** | Два независимых дистрибутива в одной папке: 5 744 из 13 111 строк `src/` (44 %) — `baias_core`, `departments_dev_it`, `departments_fin_acc`, `quality_and_privacy` — не импортируются ни одним рабочим модулем (`grep` по `src/` = 0), а `create_baias_router` не имеет ни одного маршрута к отделу (`company_ceo_and_api.py:2130-2299`). Внутренняя слоистость ADC (router/budget/ai_planner/opencode/git_workspace) хорошая. (t2) |
| **Корректность** | 20 % | **5.0** | `CompanyCEO.coordinate_task` — заглушка с текстом «prepared primary deliverable» и безусловным `COMPLETED` (`:1298-1345`); `run_cycle` заполняет отчёты отделов выдуманными цифрами (42 документа, 2 релиза, velocity 55, uptime 99.95 — воспроизведено прогоном); `execute_and_deliver` не исполняет и не копирует код; финансовая модель противоречива (`departments_fin_acc.py:325-327`). При этом router/proxy fail-closed защиты сохранены. (t2) |
| **Безопасность** | 20 % | **5.5** | Блокер прошлой сборки (`.env` в архиве) закрыт; адресных security-фиксов нет ни одного. Воспроизведены: fallback-мастер-секрет хранилища клиентских ключей (`company_ceo_and_api.py:774`), неработающий Origin-guard (500 вместо 403, `webapp.py:427-441`), `.env` без `0600` при ручном создании, произвольный `base_url`/`ftp://` в клиенте. Для multi-tenant SaaS — 3.0/10. (t3) |
| **Тесты** | 15 % | **7.0** | 185 passed, 0 failed, 0 skip, воспроизведено 7 раз, полностью офлайн; smoke CLI и GUI проходят. Минус: покрытие не измеряется, `conftest.py` нет, вместе с удалёнными DeepSeek-тестами исчезла последняя проверка выбора провайдера (`router.py:48-52` — 0 тестов). (t4) |
| **Документация** | 10 % | **3.0** | Ни один документ не изменён и не добавлен; удалены `ИНСТРУКЦИЯ_BAIAS_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md` и `.env.example`; 0 упоминаний BAIAS/`/api/baias` во всех 9 документах; README/INSTALL ломаются на `cp .env.example .env`; STATUS_REPORT описывает 0.4.2 и 85 тестов. (t5) |
| **Готовность к продукту** | 15 % | **2.5** | Документированная установка не воспроизводится (нет `.env.example`, нет `Dockerfile.executor`); живой продукт — только ADC-оркестратор; заявленные функции платформы (компании, отделы, ежемесячный цикл) либо заглушки, либо недоступны из UI/API; ни одного live-запуска на реальном провайдере. (t2, t5) |

### Итоговый балл

`0.20·3.0 + 0.20·5.0 + 0.20·5.5 + 0.15·7.0 + 0.10·3.0 + 0.15·2.5 = 0.60 + 1.00 + 1.10 + 1.05 + 0.30 + 0.375`

### **ИТОГ: 4.4 / 10**

---

## 3. Сравнение с прошлой сборкой

| Ось | Вес | Прошлая | v1.0 | Δ | Причина изменения |
|---|---:|---:|---:|---:|---|
| Архитектура | 20 % | 5.0 | **3.0** | **−2.0** | Разрыв «BAIAS-ядро ↔ ADC» не закрыт и закреплён новым роутером без маршрутов к отделам; 44 % кода недостижимо (t2) |
| Корректность | 20 % | 5.0 | **5.0** | 0 | Все C-01…C-09 в силе; C-09 закрыт частично (только DeepSeek-цены) (t2) |
| Безопасность | 20 % | 6.5 | **5.5** | **−1.0** | Принята командная оценка t3 (было 4.5 по её внутренней шкале); блокер `.env` в архиве закрыт (+), но появились G-01/G-02/G-03, S-04…S-18 не исправлены, `.env.example` удалён |
| Тесты | 15 % | 7.0 | **7.0** | 0 | Зелёность и детерминизм сохранены; 188→185 = ровно 3 удалённых DeepSeek-теста; исчезла проверка провайдера (t4; внутренняя шкала t4: 7.5→7.0, здесь приведено к общей шкале прошлого отчёта) |
| Документация | 10 % | 4.0 | **3.0** | **−1.0** | Три установочных документа удалены без замены, ни один не обновлён (t5; внутренняя шкала 5.0→3.0, приведено к прошлому баллу 4.0) |
| Готовность к продукту | 15 % | 2.5 | **2.5** | 0 | Всё так же нет работающего end-to-end; живой API `/api/baias/*` отвечает, но за ним заглушки (t2, t5) |
| **Общий балл** | 100 % | **5.1** | **4.4** | **−0.7** | |

**Ключевые факты сравнения:**

| Показатель | Прошлая сборка | v1.0 | Комментарий |
|---|---:|---:|---|
| Файлов в архиве | 173 (81 — мусор: `__pycache__`, `.pytest_cache`) | **92** | чистый артефакт ✅ |
| Тестов | 188 passed | **185 passed** | −3 = удалённые DeepSeek-тесты |
| Изменённых файлов кода | — | **7** | все — откат DeepSeek-подсистемы; нового функционала 0 |
| Секретов в архиве | `.env` с шаблоном ключа | **нет** | ✅ |
| Документов установки | README + INSTALL + `ИНСТРУКЦИЯ…md` + `.env.example` | README + INSTALL (без `.env.example`, без инструкции) | ⚠️ регресс |

**Резюме сравнения.** Новая сборка — это предыдущая сборка **минус** подсистема «прямое подключение DeepSeek API» и **минус** два установочных файла. Код ядра BAIAS не менялся ни в одной строке (`cmp` по 85 файлам), работать над его находками не начали. Реальный прогресс — гигиена артефакта (нет `.env`, нет `.pyc`) и удаление «ложного» live-скрипта; regress — установка и документация.

---

## 4. Статус прошлых находок

Легенда: ✅ закрыто · ◐ частично · ➖ сужено · ❌ не исправлено.

### 4.1 Код — C-01…C-10 (`audit/CODE_AUDIT.md`, источник t2)

| ID | Sev | Находка | v1.0 | Основание |
|---|---|---|---|---|
| C-01 | blocker | Два несвязанных «ядра», 44 % кода вне живого пути, нет API к отделам | ❌ | `grep` по `src/`=0; 10 маршрутов, отделов нет (`company_ceo_and_api.py:2130-2299`) |
| C-02 | blocker | `coordinate_task` — заглушка, ставит `COMPLETED` | ❌ | `company_ceo_and_api.py:1298-1345`, тест `test_company_ceo_and_api.py:299-304` закрепляет |
| C-03 | high | Выдуманные метрики `run_cycle` | ❌ | `:1738,1741-1743,1759-1762,1775-1777`; воспроизведено прогоном |
| C-04 | high | Fallback-мастер-секрет + самописное шифрование | ❌ | `:774`, `:797-858` |
| C-05 | high | Вымышленные рыночные данные Самары в `CityDatabase` | ❌ | `departments_dev_it.py:94,125-213,830` |
| C-06 | high | `execute_and_deliver` не исполняет/не копирует код | ❌ | `departments_dev_it.py:1704,1822,1853` |
| C-07 | medium | Противоречивая финансовая модель | ❌ | `departments_fin_acc.py:325-327,451` |
| C-08 | medium | `unknown`-резерв только ручной сверкой | ❌ | `budget.py:166-175,124-150` |
| C-09 | medium | Устаревшие ставки и зашитые даты | ◐ | DeepSeek-часть удалена; `patent_fixed_tax_rub=45_000` (`:821`), 25 % (`:859`), 6 × `date(2026,…)` |
| C-10 | medium | Фиктивные согласования, диспут глушится | ❌ | `:1498-1502`, `:1805-1813` |

**Итог по коду:** ✅ 0 · ◐ 1 · ❌ 9.

### 4.2 Безопасность — S-00…S-18 (`audit/SECURITY_AUDIT.md`, источник t3)

| ID | Sev | Находка | v1.0 |
|---|---|---|---|
| S-00 | info | DeepSeek-плейсхолдер в `.env` | ✅ подсистема и `.env` удалены |
| S-01 | high | `.env` в архиве; нет `.gitignore` | ◐ `.env` убран, `.gitignore`/`.dockerignore` по-прежнему нет, `docs/SECURITY.md:14` обещает `.gitignore` |
| S-02 | medium | Плейсхолдер как ключ; автовключение | ◐ автовключение убрано; валидации ключа нет (принимается `sk-ВСТАВЬТЕ_КЛЮЧ_СЮДА`, пробелы) |
| S-03 | medium | Чужие `.pyc` в `original-materials/` | ✅ `.pyc` в архиве нет |
| S-04 | low | `_safe_error` не маскирует `sk-…` | ❌ `webapp.py:101-103` |
| S-05 | high | Fallback мастер-ключ `ClientKeyVault` | ❌ `company_ceo_and_api.py:770-775` (воспроизведено) |
| S-06 | medium | Нет второго фактора для план/утверждение/запуск | ❌ `webapp.py:799-844` |
| S-06b | medium | `/api/baias/*` без своей авторизации | ❌ `POST /keys` → 201 без пароля |
| S-07 | low | Нет retry/rate limit | ❌ |
| S-08 | medium | Произвольный `base_url` | ➖ GUI валидирует базовый URL, клиент `Router` не валидирует (принимает `http://evil.example/v1`, `ftp://x/v1`) |
| S-09 | low | Вывод LLM в БД без скана секретов | ❌ `webapp.py:692` |
| S-10 | low | `validate_command` — мёртвый код | ❌ `security.py:13-21` |
| S-11 | medium | Шаблонные deny-правила OpenCode | ❌ `opencode.py:158-161` |
| S-12 | medium | Host-mode включается из GUI | ❌ `webapp.py:1107-1110` |
| S-13 | low | Нет rate limit GUI, `_runtime()` на запрос | ❌ `webapp.py:92-96` |
| S-14 | medium | Нет `Dockerfile.executor` | ❌ файла нет, `cli.py:83-87` падает |
| S-15 | medium | Самописная криптосхема | ❌ `company_ceo_and_api.py:797-858` |
| S-16 | medium | Нет `.dockerignore`, digest, хэшей; `pydantic`/`fastapi` не в `dependencies` | ❌ `Dockerfile:1,11`; `pyproject.toml:11` |
| S-17 | low | `--tmpfs …exec`; `ENTRYPOINT` без `CMD` | ❌ `opencode.py:169`; `Dockerfile:19` |
| S-18 | low | `env_file: [.env]` → ключ в `docker inspect` | ❌ `docker-compose.yml:9` |

**Итог:** ✅ 2 (S-00, S-03) · ◐ 2 (S-01, S-02) · ➖ 1 (S-08) · ❌ 14.

### 4.3 Тесты и документация прошлого аудита

| Находка | v1.0 |
|---|---|
| Мусор `.pytest_cache`/`__pycache__` в архиве | ✅ закрыто |
| `scripts/test_deepseek_live.py` — ложный «всё готово» с exit 0 (риск R2) | ✅ закрыто удалением |
| Покрытие не измеряется, `conftest.py` нет, lock/CI/маркеров нет | ❌ без изменений (t4) |
| Документация не описывает BAIAS, устаревшие STATUS/GUI_AUDIT | ❌ без изменений, усугублено удалением инструкции (t5) |

**Общий итог закрытия:** полностью закрыто **5** пунктов (S-00, S-03, мусор сборки, R2, частично C-09), частично **3** (S-01, S-02, S-08), не исправлено **~30**. **Блокер прошлой сборки (`.env` в публикуемом архиве) закрыт.**

---

## 5. Новые находки

| ID | Sev | Проблема | Где | Источник |
|---|---|---|---|---|
| **N-01** | **high** | `.env.example` удалён, но README:38, `docs/INSTALL_LINUX_RU.md:24`, `docker-compose.yml:9` и `docs/STATUS_REPORT_RU.md:61` на него опираются → установка ломается, а ручное создание `.env` даёт права 644 (`_load_dotenv` права не проверяет) | README.md:38; docs/INSTALL_LINUX_RU.md:24; docker-compose.yml:9; config.py:6-22 | t1 F-01, t3 G-01, t5 DOC-01 |
| **N-02** | **high** | Origin-guard падает с 500: `from fastapi import HTTPException` объявлен внутри `if password:`, а используется ниже → `UnboundLocalError`. Любой POST с `Origin` (в т.ч. same-origin) → 500; заявленная CSRF-защита не работает, теста на неё нет | webapp.py:433-441; tests/test_gui.py (нет теста) | t3 G-02 |
| **N-03** | **high** | Документация не описывает продукт: 0 упоминаний BAIAS и `/api/baias/*` в 9 документах; `ИНСТРУКЦИЯ_BAIAS…md` в архиве нет; README/INSTALL предлагают несуществующий `Dockerfile.executor` и `--provider` | README.md:1,38,143; docs/INSTALL_LINUX_RU.md:44 | t5 DOC-02, DOC-04, DOC-08 |
| **N-04** | medium | `ADC_ROUTER_PROVIDER=deepseek` из старого `.env` валит любую CLI-команду `ValueError` без миграционной подсказки | config.py:78; router.py:47-48 | t1 F-02, t2 |
| **N-05** | medium | `.env` пишется через `write_text` затем `chmod`; ошибка `chmod` глотается, а GUI сообщает «права 0600» | cli.py:74-78; webapp.py:1166,1171 | t3 G-03 |
| **N-06** | medium | Клиент не валидирует `base_url`: принимает `http://evil.example/v1` и `ftp://x/v1`, ключ уходит туда же | router.py:39-49 | t3 G-04 |
| **N-07** | medium | PUT `/api/baias/…/keys` из документации → 405 (реально POST, 201) | company_ceo_and_api.py:2193 | t5 DOC-09 |
| **N-08** | medium | `reportlab` используется `tests/test_gui.py`, но не объявлен ни в одной группе зависимостей; `Dockerfile` не копирует `scripts/` | tests/test_gui.py; pyproject.toml:11-17; Dockerfile:6-10 | t4 |
| **N-09** | low | `_write_env_settings` при `.env` без завершающего перевода строки приклеивает новую пару к последнему комментарию — настройка молча теряется | cli.py:70-74 | t2 V-01 |
| **N-10** | low | `adc setup` всегда пишет OpenRouter-конфиг и перезапишет OmniRoute-настройку без вопроса | cli.py:180-190 | t2 V-02 |
| **N-11** | low | `Settings.openrouter_api_key` без `.strip()` — пробел/`\r` попадёт в `Authorization` | config.py:76; router.py:43 | t2 V-03 |
| **N-12** | low | Редиректы `urllib` без ограничения сохраняют `Authorization`; нет проверки `Content-Type` | openrouter_proxy.py:83-104; router.py:74-90 | t3 G-05 |
| **N-13** | low | Ключеподобные литералы в тестах (`sk-or-v1-…`, `sk-proj-…`, 16 шт.) — шум для сканеров | tests/ | t3 G-06 |
| **N-14** | low | Версии расходятся: `__version__="0.3.0"`, `pyproject` 0.5.0, упаковка v1.0 | src/ai_dev_company/__init__.py:1; pyproject.toml:7 | t5 DOC-12 |
| **N-15** | low | Битые ссылки в README: `docs/B2B_AGENT_RU.md`, `test-results/*`, `original-materials/*.pdf`, `ai-dev-company-mvp-0.2.zip` | README.md:87,90,143,153 | t5 DOC-05 |

---

## 6. ТОП-10 актуальных проблем

| # | Проблема | Sev | Наслед./новая | Где |
|---|---|---|---|---|
| 1 | Платформа-ядро (отделы, CEO, ежемесячный цикл) не подключено к приложению: 44 % кода недостижимо, у API нет маршрута к отделу | blocker | C-01 ❌ | `src/` grep; `company_ceo_and_api.py:2130-2299` |
| 2 | `coordinate_task` — заглушка, ставит задаче `COMPLETED` и создаёт артефакт без работы | blocker | C-02 ❌ | `company_ceo_and_api.py:1298-1345` |
| 3 | `run_cycle` выдаёт выдуманные метрики (42 документа, 2 релиза, velocity 55, uptime 99.95) как факты месяца | high | C-03 ❌ | `company_ceo_and_api.py:1738-1777` |
| 4 | Документированная установка не воспроизводится: нет `.env.example`, нет `Dockerfile.executor`, `--provider` удалён | high | N-01/N-03 | `README.md:38`, `docs/INSTALL_LINUX_RU.md:24,44` |
| 5 | Origin-guard/CSRF-защита падает с 500 вместо 403 — заявленный барьер не работает, и его нет в тестах | high | N-02 (новое) | `webapp.py:433-441` |
| 6 | Хранилище клиентских ключей расшифровывается публичным fallback-секретом, шифрование самописное | high | S-05/S-15 ❌, C-04 ❌ | `company_ceo_and_api.py:770-858` |
| 7 | Вымышленные рыночные данные Самары выдаются как district_claims с «источником» | high | C-05 ❌ | `departments_dev_it.py:94,125-213` |
| 8 | `execute_and_deliver` не исполняет и не копирует код; `layer3_package_complete=True` безусловно | high | C-06 ❌ | `departments_dev_it.py:1704,1822,1853` |
| 9 | `/api/baias/*` доступен без аутентификации на loopback (в т.ч. привязка клиентских ключей), нет ролей | medium | S-06b ❌ | `webapp.py:470,475`; `company_ceo_and_api.py:2193` |
| 10 | Документация не описывает продукт: 0 упоминаний BAIAS/`/api/baias`, STATUS_REPORT про 0.4.2 и 85 тестов | high | N-03 | `README.md:1`; `docs/STATUS_REPORT_RU.md` |

---

## 7. Что работает и чем подтверждено

| Работает | Подтверждение |
|---|---|
| Тест-сьют зелёный и воспроизводимый | 185 passed, 14 subtests, exit 0; 7 прогонов, включая `env -i` и без `PYTHONPATH` (t4) |
| Удаление DeepSeek-подсистемы ничего не сломало | 26/26 модулей импортируются, 0 упоминаний `deepseek`, `compileall` exit 0 (t1, t4) |
| CLI работает на голом Python без зависимостей | `dependencies = []`; 36 подкоманд, `adc --help` exit 0; `doctor` корректно fail-closed (t4, t5) |
| CLI-команды обслуживания верны и соответствуют документации | `backup`/`restore`/`recover`/`task-resolve`/`budget-reconcile` — живые прогоны (t5) |
| GUI поднимается на loopback, защищён CSP/X-Frame/nosniff/Referrer-Policy, Basic-auth на `compare_digest`, ключ браузеру не возвращается | живой uvicorn (t3, t5) |
| REST API `/api/baias/*` отвечает: `GET /modes`, `POST /companies`, `POST /pricing/quote` (корректная формула), `POST /assistant-cycle` | живые запросы 200/201 (t5) |
| Router fail-closed на неопубликованную цену; консервативное удержание резерва при unknown usage; бюджетные резервы | код + тесты `tests/test_budget_router.py` (t2, t4) |
| Песочница OpenCode в Docker: `--network none`, read-only, cap-drop ALL, no-new-privileges, явный env allow-list, ключ через одноразовый loopback-прокси | код `opencode.py:174-186`, `openrouter_proxy.py:69,181-182` (t3) |
| Нет `shell=True`/`eval`/`exec`, SQL через `?`-параметры, многослойная защита от path traversal | AST+grep, тесты `test_git_workspace_safety.py`, `test_gui.py:358-359` (t3) |
| Секреты не логируются | grep по `logging/print` (t3) |
| Артефакт чистый: нет `.env`, `.pyc`, `.pytest_cache` | 92 записи zip = 92 файла (t1) |

---

## 8. План исправлений

### P0 — до любой публикации (блокеры и high)

| # | Действие | Закрывает |
|---|---|---|
| 1 | Вернуть `.env.example` (ASCII, `ADC_ROUTER_PROVIDER=openrouter`, `ADC_OPENROUTER_ENABLED=false`, без секретов); в `_load_dotenv` проверять режим `.env` (предупреждение + подсказка `chmod 600`); `docker-compose.yml`: `env_file` необязательным | N-01, S-01, S-02 |
| 2 | Починить `access_guard`: `HTTPException` на модульный уровень; тесты 403/200/401 в `tests/test_gui.py`; `ruff F823` в CI | N-02 |
| 3 | Убрать литеральный fallback `BAIAS_PLATFORM_MASTER_KEY` (`company_ceo_and_api.py:774`); без ключа — отказ хранить клиентские ключи; заменить самописную схему на `cryptography.AESGCM` | S-05, S-15, C-04 |
| 4 | Добавить маршруты к отделам (`POST /companies/{id}/departments/{dept}/run` + `DepartmentGateway`) либо явно объявить BAIAS-слой «не подключён» и убрать его из поставки | C-01 |
| 5 | Заменить `coordinate_task` и выдуманные дефолты `run_cycle` на `NotImplementedError`/`DataUnavailable`; переписать тест `:299-304` | C-02, C-03 |
| 6 | `seed_samara=False` по умолчанию; `layer3_package_complete` по факту проверки файлов; `auth_configured` — результат проверки | C-05, C-06 |
| 7 | Вернуть `Dockerfile.executor` или честно задокументировать его отсутствие и `--skip-build` | S-14, N-03 |
| 8 | Переписать README под v1.0 (BAIAS-слой, `/api/baias/*`, версии), обновить STATUS_REPORT; убрать битые ссылки | N-03, N-07, N-14, N-15 |

### P1 — до первой реальной эксплуатации

| # | Действие | Закрывает |
|---|---|---|
| 9 | Валидация `base_url` в `OpenRouterClient`/`OpenRouterTaskProxy` (http/https, без userinfo; `http://` — warning; `ftp://` — отказ), без редиректов для `/chat/completions` | S-08, N-06, N-12 |
| 10 | `/api/baias/*`: минимальный admin-токен или явный «local admin only» + отказ при внешнем интерфейсе | S-06b, S-06 |
| 11 | `_write_env_settings`: `os.open(..., 0o600)`, `chmod` до записи, ошибку не глотать; исправить склейку с комментарием | N-05, N-09 |
| 12 | `_safe_error`: добавить `sk-[A-Za-z0-9_-]{8,}`, `sk-proj-`, `gsk_`, `AIza`; переиспользовать `SECRET_PATTERNS` | S-04 |
| 13 | Нормализация/миграция `ADC_ROUTER_PROVIDER` с понятным сообщением; `.strip()` ключа; `adc setup` не перезаписывает OmniRoute-конфиг молча | N-04, N-10, N-11 |
| 14 | Добавить корневые `.gitignore` и `.dockerignore`; `pydantic`, `fastapi`, `reportlab` — в `pyproject.toml`; `scripts/` в `Dockerfile` | S-01, S-16, N-08 |
| 15 | Проверка Origin в middleware/тестах; явное подтверждение host-mode; второй фактор на «утвердить → запустить» | N-02, S-12, S-06 |

### P2 — перед публичным доступом

| # | Действие | Закрывает |
|---|---|---|
| 16 | Измерять покрытие (`pytest-cov`), добавить `conftest.py`, маркеры, `pytest-timeout`, CI | дефициты t4 |
| 17 | Тесты на выбор провайдера (`router.py:48-52`), на Origin-guard, на `.env`-права, на шаблон выдуманных метрик (регрессионные) | t4, N-02 |
| 18 | Digest-пиннинг базовых образов, `--require-hashes`, `--tmpfs …,noexec`, `CMD` | S-16, S-17 |
| 19 | retry/backoff на 429/503, rate-limiter на ключ и GUI; подключить или удалить `validate_command` | S-07, S-10, S-13 |
| 20 | Автосверка `unknown`-резервов с биллингом; конфигурируемые налоговые ставки и `as_of_date` | C-08, C-09 |
| 21 | Заменить ключеподобные литералы в тестах; добавить `detect-secrets` в CI; свести версии | N-13, N-14 |

---

## 9. Ограничения аудита

1. **Нет живых вызовов LLM.** OpenRouter/OmniRoute не вызывались: в артефакте нет ключей, чужие бюджеты не расходуются. `validate_api_key`, `available_models`, `complete` проверены чтением кода и моками тестов, не реальными ответами.
2. **Нет Docker.** `docker build`/`docker run` не выполнялись; `Dockerfile.executor` в поставке отсутствует. Конфигурация песочницы оценена по коду.
3. **Нет `opencode`.** Реальный `opencode run` в контейнере не запускался; адаптер и прокси проверены тестами с локальными mock-серверами.
4. **Установка проверена частично:** `pip install -e '.[all]'` в офлайн-venv падает на `setuptools` (среда), поэтому полный цикл установки с сети не воспроизводился; проверены структура `pyproject.toml`, шаги CLI и ответы API.
5. **Оценки — экспертные**, шкала 0–10; веса заданы контрактом (архитектура/корректность/безопасность по 20 %, тесты 15 %, документация 10 %, готовность 15 %). Для мультиарендного SaaS-сценария безопасность оценивается в 3.0/10 (t3) — при таком позиционировании общий балл опустится до ~3.9.
6. **Python-версии:** прогон на 3.13.5; 3.11/3.12 не проверялись.
7. **Дерево поставки** после аудита возвращено к исходным 92 файлам (удалены `__pycache__`, `.pytest_cache`, `.adc-data`, временные каталоги).
8. Все ссылки на строки — нумерация **новой** сборки (`audit/startup-platform/baias-platform/src/ai_dev_company/…`).

---

## Приложение: карта отчётов

| Отчёт | Строк | Что содержит |
|---|---:|---|
| `audit/STARTUP_INVENTORY.md` | 272 | инвентарь, diff 7 файлов, проверка удаления `deepseek_direct` |
| `audit/STARTUP_CODE_AUDIT.md` | 167 | C-01…C-10, оценки модулей, новые находки V-01…V-03 |
| `audit/STARTUP_SECURITY_AUDIT.md` | 327 | S-00…S-18, G-01…G-06, сегментные оценки |
| `audit/STARTUP_TEST_AUDIT.md` | 241 | 185 passed ×7, smoke, воспроизводимость, качество тестов |
| `audit/STARTUP_DOCS_AUDIT.md` | 274 | документы, DOC-01…DOC-13, живые прогоны установки и API |
| `audit/STARTUP_PLATFORM_REPORT.md` | этот | свод с баллами, сравнением и планом |
| Сырьё | — | `audit/_raw/{inventory,security,docs,startup-pytest.txt}` |
