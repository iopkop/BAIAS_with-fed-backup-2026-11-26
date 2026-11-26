# Сводный технический паспорт проекта BAIAS v1.0 (для ИИ-агента и разработчика)

Дата сборки: `2026-11-05`
Статус автотестов: **`188 passed, 0 failed`** (`pytest`), `smoke_cli.py PASS`, `smoke_gui.py PASS`, `test_deepseek_live.py PASS`.

## 1. Структура единого архива `BAIAS_FULL_ALL_IN_ONE_2026-11-05.zip`

В этом архиве собраны **все материалы, исходный код обеих версий и обновлённая база знаний Obsidian** в одном месте:

1. `00_AGENT_OVERVIEW_AND_STATUS.md` — этот файл: карта архитектуры, список модулей, результаты тестов и детали замены OpenRouter на DeepSeek API во второй версии.
2. `01_ИНСТРУКЦИЯ_УСТАНОВКА_И_ИСПОЛЬЗОВАНИЕ.md` — подробная пошаговая инструкция по установке, настройке `.env`, запуску веб-интерфейса (`adc gui`), CLI (`adc`) и REST API (`/api/baias/*`) для обеих версий.
3. `Version_1_OpenRouter_Edition/` — полная исходная кодовая база **Версии 1**, преднастроенная на работу через мультимодельный шлюз **OpenRouter** (`https://openrouter.ai/api/v1`) и бесплатный прокси **OmniRoute**.
4. `Version_2_DeepSeek_Direct_Edition/` — полная исходная кодовая база **Версии 2**, в которой шлюз по умолчанию полностью переведён на прямое подключение к **официальному API DeepSeek** (`https://api.deepseek.com/v1`, ключ `DEEPSEEK_API_KEY`, модели `deepseek-chat` и `deepseek-reasoner`).
5. `ObsidianVault-BAIAS/` — полное обновлённое хранилище Obsidian со всеми документами проекта (`ТЗ v1.3 — BAIAS.md`, `Транскрипт допроса — BAIAS.md`, `development-plan-v2.md`, `Development Plan.md`) и синхронизированным зеркалом кода `Projects/BAIAS/ADC отдел/ADC-current/Files/`.

## 2. Что именно изменено во Второй версии (`Version_2_DeepSeek_Direct_Edition`) для прямой работы через API DeepSeek

Во второй версии (`Version_2_DeepSeek_Direct_Edition`) подключение через OpenRouter заменено на прямое обращение к официальному API DeepSeek (`https://api.deepseek.com/v1`):

- **`src/ai_dev_company/deepseek_direct.py`**:
  - Содержит константы `DEEPSEEK_BASE_URL = "https://api.deepseek.com/v1"`, `DEEPSEEK_DEFAULT_MODEL = "deepseek-chat"` (DeepSeek-V3) и `DEEPSEEK_CEO_MODEL = "deepseek-reasoner"` (DeepSeek-R1).
  - Содержит встроенную таблицу официальных тарифов DeepSeek API (`$0.27 / 1M` вход и `$1.10 / 1M` выход для `deepseek-chat`; `$0.55 / 1M` вход и `$2.19 / 1M` выход для `deepseek-reasoner`) и флаги `supports_tools=True`, так как эндпоинт `GET https://api.deepseek.com/v1/models` возвращает стандартный OpenAI-формат без поля `pricing`.
- **`src/ai_dev_company/config.py`**:
  - По умолчанию `router_provider = "deepseek"`, `openrouter_base_url = "https://api.deepseek.com/v1"`, `opencode_model = "deepseek-chat"`.
  - Читает ключ напрямую из переменной окружения `DEEPSEEK_API_KEY` (с резервным чтением `OPENROUTER_API_KEY` для обратной совместимости).
  - Автоматически устанавливает маршруты ролей: `{"default":["deepseek-chat"],"ceo":["deepseek-reasoner","deepseek-chat"],"reviewer":["deepseek-reasoner","deepseek-chat"]}`.
- **`src/ai_dev_company/router.py` и `src/ai_dev_company/openrouter_proxy.py`**:
  - При `provider="deepseek"` валидация ключа `validate_api_key()` выполняется через авторизованный `GET /models` к `https://api.deepseek.com/v1/models` (вместо специфичного для OpenRouter эндпоинта `/key`).
  - При вызове `POST /chat/completions` исключён специфичный для OpenRouter параметр `"usage": {"include": True}`, который вызывает ошибку схемы в строгом API DeepSeek. Токены `prompt_tokens` и `completion_tokens` считываются из стандартного поля `usage` ответа DeepSeek и тарифицируются бюджетным контроллером ADC.
- **`src/ai_dev_company/cli.py`, `webapp.py`, `web/index.html`, `web/app.js`**:
  - Команда `adc setup` во второй версии по умолчанию запрашивает `DeepSeek API key`, проверяет его на `https://api.deepseek.com/v1/models` и сохраняет `DEEPSEEK_API_KEY` в `.env`.
  - В веб-интерфейсе (`adc gui` -> «Настройки») первым пунктом выбран провайдер `DeepSeek API — прямое подключение для тестов` с адресом `https://api.deepseek.com/v1`.
- **`scripts/test_deepseek_live.py`**:
  - Автономный скрипт быстрой самопроверки (не требует Docker): тестирует все 4 отдела BAIAS, арбитраж Общего CEO и изоляцию баз данных, а при наличии `DEEPSEEK_API_KEY` в `.env` выполняет реальный тестовый запрос к `https://api.deepseek.com/v1/chat/completions`.

## 3. Реализованные модули платформы BAIAS (ТЗ v1.3, Этапы 0–6)

| Модуль в `src/ai_dev_company/` | Тестовый набор в `tests/` | Реализованная функциональность и закрытые требования ТЗ v1.3 |
| :--- | :--- | :--- |
| `baias_core.py` | `test_baias_core.py` (20 тестов) | Режимы `A/B/C/D` (`APP-01..03`), карточка запроса с `verbatim_text`, 3 слоя памяти с обязательным подтверждением клиента (`CORE-06`), реестр направляющих вопросов (`OQ-3`), шлюз `DepartmentGateway`, акт приёмки (`CORE-07`), калькулятор тарифов и скидок (`MON-01..02`). |
| `quality_and_privacy.py` | `test_quality_and_privacy.py` (14 тестов) | Фильтр персональных данных по 152-ФЗ `PIIScrubber` (ИНН, СНИЛС, паспорта, расчётные счета, карты, телефоны, email, ФИО с обратимой детокенизацией), контроллер качества `QualityController` (`CORE-05`, `Q-01..03`), валидатор Паспорта IT-проекта (`IT-05`), детерминированный парсер выписок `1CClientBankExchange` и CSV (`DATA-01`). |
| `departments_fin_acc.py` | `test_departments_fin_acc.py` (7 тестов) | **Отдел Финансов** (`FIN-01..04`: категоризация ДДС, БДДС, unit-экономика, точка безубыточности, кассовые разрывы, сценарный анализ) и **Отдел Бухгалтерии-ассистента** (`ACC-01..05`: календарь ФНС 2026, расчёт УСН 6%/15%, ОСНО, НДС, страховых взносов, сверка выписок, жёсткий запрет автоподписи деклараций). |
| `departments_dev_it.py` | `test_departments_dev_it.py` (9 тестов) | **Отдел Развития и улучшения** (`DEV-01..04`: декомпозиция целей, ICE/RICE-скоринг гипотез, справочник ОКВЭД с жёстким отказом без подтверждения кода, роадмап) и **Отдел IT / Разработки** (`IT-01..05`: генерация ТЗ по ГОСТ 34 / IEEE 830, проверка безопасности, связка с конвейером ADC). |
| `company_ceo_and_api.py` | `test_company_ceo_and_api.py` (11 тестов) | Физическая изоляция компаний (`DEL-01`: отдельная SQLite БД и директория на каждую компанию), шифрованное хранилище ключей `ClientKeyVault`, арбитраж межотдельческих конфликтов `CompanyCEO` (карточка развилки с 2–3 вариантами решения), ежемесячный цикл «Помощника» `MonthlyAssistantCycle` и FastAPI-роутер `/api/baias/*`. |
| `deepseek_direct.py` + `router.py` + `openrouter_proxy.py` | `test_deepseek_provider.py` (3 теста) + 124 базовых теста ADC | Прямая работа с `DeepSeek API` (`deepseek-chat`, `deepseek-reasoner`) и мультимодельным шлюзом `OpenRouter` / `OmniRoute`, исправление зависаний `ThreadingHTTPServer` и `subprocess.run`. |
