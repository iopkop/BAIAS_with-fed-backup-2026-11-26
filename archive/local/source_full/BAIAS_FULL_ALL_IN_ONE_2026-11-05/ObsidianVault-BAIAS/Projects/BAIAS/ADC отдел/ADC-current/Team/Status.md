# ADC-current & BAIAS Core — статус

> Обновлено: `2026-11-05`

## Этап
- [x] Этап 0: Стабилизация `ADC v0.5.0` (устранено зависание `pytest` и прокси-потоков) + План разработки v2
- [x] Этап 1: Ядро компании (`baias_core.py`, `quality_and_privacy.py`, `company_ceo_and_api.py`)
- [x] Этап 2–5: Пакеты 4 отделов (`departments_dev_it.py`, `departments_fin_acc.py`)
- [x] Этап 6: Ежемесячный цикл «Помощник основной компании» и FastAPI-роутер `/api/baias/*` в `webapp.py`

## Сделано
- Починены блокировки `ThreadingHTTPServer`/`UnixStreamServer` и дескрипторов `subprocess.run` в `ADC v0.5.0`.
- Разработаны и протестированы модули:
  - `src/ai_dev_company/baias_core.py` (режимы A/B/C/Помощник, карточка запроса, 3 слоя памяти SQLite, 18 направляющих вопросов, шлюз и акт приёмки, калькулятор подписки).
  - `src/ai_dev_company/quality_and_privacy.py` (`PIIScrubber` по 152-ФЗ, `QualityController`, `ITProjectPassport`, парсер `1CClientBankExchange`/CSV).
  - `src/ai_dev_company/departments_fin_acc.py` (Отделы «Финансы» и «Бухгалтерия-ассистент», платёжный календарь, кассовые разрывы, «Что если», налоговый календарь РФ, `DraftConsentGate`).
  - `src/ai_dev_company/departments_dev_it.py` (Отделы «Развитие» с базой районов Самары и «IT» с офлайн-шаблонами и 3-слойной приёмкой).
  - `src/ai_dev_company/company_ceo_and_api.py` (физическая изоляция инстансов компаний, шифрование API-ключей, очередь задач, ежемесячный цикл «Помощника» и FastAPI-роутер `/api/baias/*`).
- Полный набор автотестов: **185 passed, 0 failed** (`smoke_cli.py PASS`, `smoke_gui.py PASS`).

## Дальше
- [ ] Живой прогон Docker + OpenCode на целевой Linux-машине (`adc doctor` + `adc develop`)
- [ ] Загрузка реальной банковской выписки пилотного бизнеса из Самары (Этап 7)
