# BAIAS Startup Platform v1.0 — аудит безопасности (t3)

Задача: **t3 [security]** команды `baias-startup-platform-audit`.
Аудитор: `security-auditor`. Дата: 2026-11-05. Attempt `67010f6e`.
Предыдущий отчёт: [`SECURITY_AUDIT.md`](SECURITY_AUDIT.md) (BAIAS v1.0 DeepSeek Edition, 19 находок S-00…S-18).

## 0. Резюме

| | Прошлая сборка (DeepSeek Edition) | Новая сборка (Startup Platform v1.0) |
|---|---|---|
| Блокер публикации (`.env` в архиве) | **есть** | **закрыт** |
| Реальные секреты в архиве | нет (плейсхолдер) | **нет** (dot-файлов в архиве нет вообще) |
| Находок high | 2 | **2** (S-05 сохранилась, + новая G-02) |
| Находок medium | 9 | **10** |
| **Оценка безопасности** | **4.5 / 10** («не публиковать в текущем виде», блокер S-01) | **5.5 / 10** («условно пригодно для одного доверенного оператора на loopback; не публиковать как multi-tenant»; блокера уровня «утечка секрета» нет, но есть 2 high в модели доверия) |

Коротко, что изменилось:

1. **Главное — сделано:** в архиве нет ни `.env`, ни любого другого dot-файла, нет `__pycache__`/`.pytest_cache`, нет картинок/бинарников с секретами. Прошлый блокер публикации закрыт, и закрыт полностью, а не замаскирован.
2. **Подсистема «прямое подключение DeepSeek» откачена целиком**, в т.ч. её слабые места: платформенный DeepSeek-ключ больше не смешивается с `OPENROUTER_API_KEY`, `ADC_OPENROUTER_ENABLED` больше не включается автоматически от наличия ключа (`config.py:75` → `False`), а «смешанный» ключ из двух переменных окружения (`deepseek_key or openrouter_key`) ушёл.
3. **Из 19 старых находок закрыто 2** (S-00, S-03), **частично 2** (S-01, S-02), **сужено 1** (S-08), **не исправлено 14**. Все исправления — следствие отката 7 файлов; целевых security-фиксов в этой сборке не было ни одного.
4. **Новые находки: 6**, из них 1 high (G-02 cross-origin guard падает с 500) и 2 medium.
   - **G-01 [high, регресс]** `.env.example` удалён, хотя README и `docs/INSTALL_LINUX_RU.md` строят на нём установку. Это UX-дефект (он же F-01 в инвентаре), но у него есть security-следствие: пользователь создаёт `.env` руками без `CP` → ключ пишется открыто, и поменять это можно только через `adc setup`/GUI.
   - **G-02 [high, наследие]** `access_guard` при **любом** POST с заголовком `Origin` падает в 500 (`UnboundLocalError`), т.е. заявленная в `SECURITY.md`/`ARCHITECTURE.md` Origin-защита от CSRF не работает вовсе. В форме «любой Origin → отказ» защита была бы, но фактически ответ 500 приходит и для того же origin — значит либо браузерный GUI ломается, либо (в конфигурациях без этой ошибки) cross-origin запрос проходит. Воспроизведено, см. §3.
   - **G-03 [medium]** GUI сохраняет `.env` через `path.write_text`, а `chmod(0o600)` идёт уже после записи → при `umask 022` файл на мгновение лежит с 644. Плюс нет `try/finally` — при ошибке chmod права остаются широкими.
5. **Что по-прежнему держит оценку низко:** самописный мастер-ключ хранилища клиентских ключей (S-05, воспроизведено: ключ клиента расшифровывается зашитой константой), отсутствие авторизации/ролей у `/api/baias/*` на loopback (S-06b, воспроизведено: создание компании и привязка ключа — 201 без пароля), отсутствие `Dockerfile.executor`, отсутствие `.gitignore`/`.dockerignore`, отсутствие пиннинга зависимостей, отсутствие rate-limit/retry.
6. **Сильные стороны сохранены без регресса:** ключ не логируется, `shell=True`/`os.system`/`eval`/`exec` — 0 в поставляемом коде, все 20 `subprocess` — списки аргументов, SQL только параметризованный, path traversal закрыт в 4 слоях, Docker-песочница (`--network none`, read-only rootfs, `--cap-drop ALL`, no-new-privileges, non-root, лимиты) цела, task-proxy держит реальный ключ вне контейнера, GUI по умолчанию на loopback и отказывается стартовать на внешнем интерфейсе без пароля, `docs/SECURITY.md` честно перечисляет остаточные риски.

**Вердикт:** «пригодно для одного доверенного оператора на локальной машине; **непригодно** как публикуемый multi-tenant SaaS». Публиковать как MVP можно при закрытии high (S-05, G-01, G-02) и P0 из §6.

### Severity

`blocker` — нельзя публиковать в таком виде; `high` — исправить до первой реальной эксплуатации; `medium` — исправить в ближайшем релизе; `low` — гигиена.

### Условия и метод

| Параметр | Значение |
|---|---|
| Артефакт | `~/Загрузки/BAIAS_Startup_Platform_v1.0.zip`, sha256 `43a15ed0…1397b4`, 336 407 B, 92 записи |
| Распаковка | `audit/startup-platform/baias-platform` (корень `<ROOT>`) |
| Прошлая сборка | `audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition` |
| Метод | чтение кода, AST-проверки, **живые прогоны**: `TestClient` в `audit/.venv`, конструкторы `Router`/`ClientKeyVault`, целевые функции. Реальный сетевой вызов OpenRouter/OmniRoute **не выполнялся** — ключей в артефакте нет, а чужие бюджеты не расходуются |
| Маскирование | значения секретов не выводятся; только длина, префикс, класс символов |
| Сырьё | [`security-evidence.txt`](_raw/security/security-evidence.txt) (полный вывод), [`repro.sh`](_raw/security/repro.sh) (воспроизведение) |

Все выводы §1–§5 воспроизводятся `bash audit/_raw/security/repro.sh` без сети.

### Сегменты аудита (все проверены)

| Сегмент | Что проверено | Итог |
|---|---|---|
| Состав архива | 92 записи, dot-файлы, кэш, `.pyc`, бинарники | ✅ dot-файлов 0, кэша 0 |
| Секреты | скан `sk-`/`gsk_`/`AIza`/`ghp_`/`AKIA`/PEM, ручная триаж 26 совпадений | ✅ 0 настоящих ключей |
| Исполнение | AST по `src`+`scripts`: `eval/exec/subprocess(**kw)`; grep `shell=True`/`os.system` | ✅ 0 опасных |
| SQL | `execute(f"…")`, склейки строк | ✅ все f-string — литералы/allow-list |
| Пути | `resolve()`+`relative_to()` в `security.py`, `git_workspace.py`, `webapp.py`, `company_ceo_and_api.py` | ✅ 4 слоя |
| GUI | Basic-auth, Origin-guard, CSP, статика, выдача файлов | ⚠️ **G-02** (Origin-guard падает) |
| LLM-клиент | ключ, логи, таймауты, allow-list URL, бюджет | ℹ️ S-04/S-08/S-09 без изменений |
| Песочница | argv `docker run`, env allow-list, task-proxy | ✅ цела; ❌ образ не собирается (S-14) |
| Крипто | `ClientKeyVault` | ❌ S-05/S-15 воспроизведены |
| Цепочка поставки | Dockerfile/compose/pyproject | ❌ S-16/S-17/S-18 |

---

## 1. Сверка с прошлым аудитом: S-00 … S-18

Легенда: ✅ закрыто · ◐ частично · ➖ сужено · ❌ не исправлено · ⚠️ регресс.
Столбец «стало» — факт этой сборки, со ссылкой на строку `<ROOT>/<файл>:<n>` (нумерация новой сборки).

| ID | Sev (было) | Было | Стало | Вердикт |
|---|---|---|---|---|
| **S-00** | info | `DEEPSEEK_API_KEY` — кириллический плейсхолдер в `.env`; `.env` ≡ `.env.example` | В архиве **нет** ни `.env`, ни `.env.example`; `grep -i deepseek` по 92 файлам — 0 совпадений; `OPENROUTER_API_KEY` читается из env (`config.py:76`), по умолчанию пуст (проверено: `key_len=0`) | ✅ **закрыто** |
| **S-01** | high | `.env` в публикуемом zip; нет `.gitignore`; права zip 664 | `.env` и `.pytest_cache`/`__pycache__` убраны — публикация больше ничего не »утекает» через распаковку. НО: в 92 записях **нет** `.gitignore` (grep по всему дереву = 0 файлов `*gitignore*`), и `docs/SECURITY.md:14` по-прежнему обещает `.gitignore` с «common credentials». `git init && git add -A` в распакованной папке по-прежнему добавит `.env`, как только пользователь его создаст (а он **обязан** это сделать — см. G-01) | ◐ **частично** — блокер ушёл, гигиена нет |
| **S-02** | medium | Плейсхолдер принимался за ключ; `ADC_OPENROUTER_ENABLED=true` в шаблоне | Компонент «плейсхолдер как ключ» **устранён вместе с подсистемой**: ключ DeepSeek больше не попадает в `openrouter_api_key`, `enabled_default` больше нет, `config.py:75` → `False`. Проверено живьём: `provider=openrouter, enabled=False, key_len=0`. НО: плейсхолдер-детекции нет и на OpenRouter-пути — `Settings` и `Router` принимают `sk-ВСТАВЬТЕ_КЛЮЧ_СЮДА` (21 симв., 16 кириллических), ключ с пробелами и пустой ключ (`enabled=True` при `api_key=""`); в сеть с таким ключом не уйдёт только потому, что `adc setup`/GUI проверяют ключ через `/key`, а `_load_dotenv` не проверяет права `.env` (шаг 3 рекомендации S-01 не сделан) | ◐ **частично** |
| **S-03** | medium | `original-materials/` с чужими `.pyc` | `original-materials/` = 20 текстовых файлов, `.pyc` нет; в новом zip никаких `.pyc` вообще (было 98 записей с кэшем → 92 без) | ✅ **закрыто** |
| **S-04** | low | `_safe_error` не маскирует обычные `sk-…` | `webapp.py:101-103`: `OPENROUTER_API_KEY=`, `Bearer`, **только** `sk-or-v1-`. Превью на 6 форматах: `sk-0123456789…`, `sk-proj-…`, `gsk_…`, `AIza…` **не редактируются**; `DEEPSEEK_API_KEY=` больше не редактируется (из шаблона убрана DeepSeek-ветка, общей замены не добавлено). Утечает через `last_error` в `gui_project_state` и через `/api/projects/{id}` | ❌ **не исправлено** (хуже на 1 шаблон) |
| **S-05** | high | Fallback мастер-ключ `ClientKeyVault` | `company_ceo_and_api.py:770-775` **дословно тот же** литерал. Воспроизведено живьём: ключ клиента, сохранённый без env-переменной, расшифрован новым `ClientKeyVault()` с дефолтом → `True`. Т.е. «чужой `company.sqlite3` = открытые клиентские ключи» | ❌ **не исправлено** |
| **S-06** | medium | «план → утверждение → запуск» из тех же HTTP-запросов без второго фактора | `webapp.py:799-844` не менялся; `orchestrator.run_task` по-прежнему требует task-approval для medium+ — модель та же | ❌ **не исправлено** |
| **S-06b** | medium | `/api/baias/*` без собственной авторизации/ролей | `webapp.py:470,475` — роутер включён с общим `Depends(access_guard)`, своего guard нет. Воспроизведено: на loopback без `ADC_GUI_PASSWORD` → `GET /api/baias/modes` 200, `POST /api/baias/companies` **201**, `POST …/keys` (привязка клиентского ключа) **201** без аутентификации. Ролей/tenant-токена нет. Без пароля действует только Origin-guard, а он сломан (G-02). С паролем guard работает: 401 без/с неверным, 200 с верным | ❌ **не исправлено** |
| **S-07** | low | Нет retry/backoff, нет rate limiter | `router.py` в этой части не менялся; `webapp.py` — тоже (новый `_runtime()` на запрос) | ❌ **не исправлено** |
| **S-08** | medium | Произвольный `base_url`, в т.ч. `http://` | GUI ставит `http(s)` без userinfo/query (`webapp.py:1004-1008`) — сохранено. DeepSeek-URL из дефолтов убраны. НО ввод настраивается по `ADC_OPENROUTER_BASE_URL` (`config.py:77`) без валидации, а **`Router` не валидирует base_url вообще**: принял `http://evil.example/v1` и даже `ftp://x/v1`. Ключ уходит туда же | ➖ **сужено**, корневая часть (клиент) не исправлена |
| **S-09** | low | `review_text` в БД без скана на секреты в выводе LLM | `webapp.py:692` по-прежнему `SELECT * FROM agent_runs` → `review_text` возвращается в `/api/projects/{id}`. Скана на секреты нет. `PIIScrubber`/`SECRET_PATTERNS` в `quality_and_privacy.py` есть, но к этому пути не подключены | ❌ **не исправлено** |
| **S-10** | low | `validate_command` не используется | `security.py:13` по-прежнему импортируется только `ensure_within_workspace`; `validate_command` — мёртвый код, ложное ощущение защиты | ❌ **не исправлено** |
| **S-11** | medium | Шаблонные deny-правила OpenCode (`rm -rf *`) | `opencode.py:158-161` дословно те же | ❌ **не исправлено** |
| **S-12** | medium | Host-режим включается из GUI без подтверждения | `webapp.py:1107-1110` не менялся; `ADC_OPENCODE_MODE=host` по-прежнему сохраняется из настроек GUI | ❌ **не исправлено** |
| **S-13** | low | Нет rate limit GUI, новый `_runtime()` на запрос | Без изменений (`webapp.py:92-96`) | ❌ **не исправлено** |
| **S-14** | medium | Нет `Dockerfile.executor` | `find -iname '*executor*'` пуст; `cli.py:83-87` бросает `Dockerfile.executor not found`; `docs/SECURITY.md:9,27` продолжают ссылаться на sandbox и на «закреплённый в `Dockerfile.executor` opencode-ai@1.19.4» | ❌ **не исправлено** |
| **S-15** | medium | Самописная криптосхема вместо AES-GCM/Fernet | `company_ceo_and_api.py:797-858` дословно тот же код: PBKDF2-HMAC-SHA256 100 000 итераций, самописный HMAC-CTR (`_xor_keystream :808-823`), Encrypt-then-MAC + `compare_digest`. Схема рабочая, но самописная | ❌ **не исправлено** |
| **S-16** | medium | Нет `.dockerignore`, digest-пиннинга, `--require-hashes` | `.dockerignore` в сборке нет; `Dockerfile:1` `FROM python:3.12-slim` без digest; `Dockerfile:11` `pip install ".[all]"` без хэшей; `pyproject.toml:11` `dependencies = []` — **`pydantic` и `fastapi` не объявлены прямыми зависимостями**, хотя импортируются напрямую (`webapp.py:20,32`) | ❌ **не исправлено** |
| **S-17** | low | `--tmpfs /tmp:…,exec`; `ENTRYPOINT` без `CMD` | `opencode.py:169` `--tmpfs /tmp:rw,exec,nosuid,nodev,…`; `Dockerfile:19` `ENTRYPOINT ["adc"]` без `CMD` | ❌ **не исправлено** |
| **S-18** | low | `env_file: [.env]` → ключ в `docker inspect` | `docker-compose.yml:9` — без изменений, и теперь **без `.env.example`** файла для `env_file` в архиве нет вообще (влияет на запуск, см. G-01) | ❌ **не исправлено** |

**Итог сверки:** ✅ 2 (S-00, S-03) · ◐ 2 (S-01, S-02) · ➖ 1 (S-08) · ❌ 14.
Полностью или частично закрыто **5 из 19**. Все закрытия — побочный эффект удаления `.env`/`deepseek_direct`; ни одна рекомендация не реализована адресно.

### Что дал откат DeepSeek-подсистемы именно для безопасности (проверено)

| Проверка | До | После |
|---|---|---|
| `grep -rni deepseek` по артефакту | сотни строк в 7 файлах кода + `.env` | **0** |
| Дефолт провайдера (`config.py:50`) | `deepseek` с `https://api.deepseek.com/v1` | `openrouter` |
| Смешивание ключей (`deepseek_key or openrouter_key`) | было | убрано; ключ — только `OPENROUTER_API_KEY` |
| Авто-включение интеграции от наличия ключа | `enabled_default=True` | удалено, `False` |
| Область редакции `_safe_error` | `(?:openrouter|deepseek)_api_key` | `(?:openrouter_api_key)` — **уже́** (см. S-04) |
| Допустимые провайдеры в роутере (`router.py:47`) | `{openrouter, omniroute, deepseek}` | `{openrouter, omniroute}`; живьём: `openai` / `''` / `deepseek` → `ValueError` |
| Устаревший `.env` c `ADC_ROUTER_PROVIDER=deepseek` | — | 👎: `Settings.from_env()` значение не нормализует (`config.py:78`), `OpenRouterClient` бросает **голый** `ValueError` без подсказки «переменная устарела» (F-02 инвентаря; у UX-эффекта есть и security-сторона: пользователь чинит это правкой `.env` руками, см. G-01) |

---

## 2. Новые и изменённые файлы

Проверены все 7 изменённых файлов построчно по diff'ам [`_raw/inventory/diffs/`](_raw/inventory/diffs/) плюс 85 побайтно идентичных (по инвентарю t1 — изменений в них быть не может; выборочно перепроверены `company_ceo_and_api.py`, `opencode.py`, `openrouter_proxy.py`, `git_workspace.py`, `security.py`, `quality_and_privacy.py`).

| Файл | Что изменилось | Безопасность |
|---|---|---|
| `config.py` | −22/+7 строк: удалена ветка DeepSeek | ✅ нет приёма смешанного ключа, `enabled=False` по умолчанию. ⚠️ ключ/base_url/провайдер без валидации (S-02/S-08) |
| `router.py` | −26/+10: убран DeepSeek, `usage:{include:true}` теперь безусловно | ✅ нет регресса; ключ — только `Authorization: Bearer`; ошибки не содержат заголовков (⚠️ S-08: base_url не валидируется) |
| `openrouter_proxy.py` | −16/+6: каталог без DeepSeek-цен | ✅ токен `token_urlsafe(32)`, точное сравнение, allow-list маршрутов/модели, лимиты 8/20 МБ, сокет 0700/0600, TCP только на `127.0.0.1`. ✅ логирование по-прежнему отсутствует — промпты/ответы не пишутся |
| `webapp.py` | −22/+10: убраны DeepSeek-ветки, `_safe_error` **сужен** | ⚠️ S-04 стал шире; **G-02** (Origin-guard) — находка в этом файле; CSP/anti-framing/статика/выдача файлов — без регресса |
| `cli.py` | −2/+1: убран `--provider` | ✅; `_setup_command` по-прежнему пишет `.env` через `_write_env_settings` (`0600` после записи — см. G-03) |
| `web/app.js` | −7/+5: нет DeepSeek-дефолтов | ✅ XSS-гигиена цела: 27 `innerHTML`, но все интерполяции проходят через `esc()` (`app.js:7-9`), `outerHTML` — только с `esc(label(...))`; внешних `fetch` нет |
| `web/index.html` | −1/+1: удалён `<option value="deepseek">` | ✅; inline-скриптов/`onclick` нет, CSP `default-src 'self'` совместим |

**Секреты в новых/изменённых файлах:** нет. Скан `sk-[A-Za-z0-9_-]{8,}` по всему дереву дал 26 совпадений, все 26 вручную триажированы:

- 9 — **ложные**: `sk-critical`/`sk-table-wrap` в `app.css`, `ta sk-specific` (подстрока «ta**sk-**specific» в тексте «tas**k-s**pecific») в `index.html:121`, `orchestrator.py:67`, `docs/*.md` (4 файла);
- 1 — **класс-паттерн редактора**: `re.sub(r"sk-or-v1-…` в `webapp.py:103`;
- 16 — **тестовые литералы**: `sk-or-v1-secretkey…`, `sk-proj-1234567890…`, `sk-proj-ab…`, `sk-1234567890…`, `sk-grown-metrics`, `sk-scoped-…` и т.п. в `tests/`. Это заглушки, не ключи, но рекомендация S-00 («заменить на `sk-or-v1-EXAMPLE…`, чтобы CI-сканеры не шумели») **не выполнена**.
- Настоящих ключей, PEM-блоков, `AKIA…`, `ghp_…`, `AIza…`, `xox…` — **0**.

Логирование: единственный `logging`-канал — `webapp.py:44` (`LOG.exception` в 4 местах: `:306,331,390,450`), ни в одном нет ключа/заголовков; `cli.py:194` — отказ от вывода ключа; `print` в `webapp.py:1183,1190` — статические строки. **Секреты не логируются** — без регресса.

---

## 3. Новые находки

### G-01 [high, регресс] `.env.example` удалён, но установка на нём построена → `security`-значимый обход `chmod 600`

В архиве нет `.env.example` (92 записи, `unzip -Z1 | grep -c '\.env'` = 0). При этом:

| Документ | Строка | Утверждение |
|---|---|---|
| `README.md` | 38-39 | `cp .env.example .env` + `chmod 600 .env` |
| `docs/INSTALL_LINUX_RU.md` | 24-25 | `cp .env.example .env` + `chmod 600 .env` |
| `docs/SECURITY.md` | 14 | «`.gitignore` исключает common credentials». В сборке `.gitignore` нет |
| `docs/STATUS_REPORT_RU.md` | 61 | «`.env` отсутствует, `.env.example` присутствует — PASS» |
| `docker-compose.yml` | 9 | `env_file: [.env]` — обязателен для `docker compose` |

Следствие: документированная установка на чистой машине падает на первой команде (`cp: cannot stat '.env.example'`), а следующий разумный шаг пользователя — `touch .env` / `nano .env` / `echo OPENROUTER_API_KEY=… > .env`. Такой файл с `umask 022` создаётся с правами **644**, и никакой код проекта его права не исправляет: `_load_dotenv` (`config.py:6-22`) читает `.env`, но `mode` не проверяет и не чинит, а `_write_env_settings` вызывается только из `adc setup`/GUI. Итог — **ключ читается другими пользователями хоста** — ровно тот риск, который закрывала рекомендация шага 3 S-01.
Дополнительно `docker compose` без `.env` будет падать с `env file .env not found`, толкая пользователя к быстрому `touch .env` с тем же исходом.

*Исправление:* вернуть `.env.example` (ASCII-плейсхолдер `OPENROUTER_API_KEY=`, `ADC_OPENROUTER_ENABLED=false`, без секретов); в `_load_dotenv` добавить проверку режима (`stat.S_IMODE & 0o077` → `LOG.warning` c подсказкой `chmod 600 .env`), опционально авто-`chmod 0600`; поправить `STATUS_REPORT_RU.md:61`; в `docker-compose.yml` заменить `env_file: [.env]` на `env_file: - path: .env, required: false`.

**Тип публикации влияет на P-likelihood, но не на факт:** на MVP-сборке «для одного разработчика» это скорее «сломает первый шаг»; на сборке, которая объявляет себя multi-tenant SaaS, — это путь к ключу в файле с правами 644 и одновременно к `git add -A .env` (S-01 не закрыт).

### G-02 [high, наследие, ранее не обнаружено] Origin-guard (`access_guard`) падает с 500 на любом cross-origin POST — заявленная CSRF-защита не работает

`webapp.py:427-441`:

```python
def access_guard(request, credentials=Depends(security)):
    password = os.getenv("ADC_GUI_PASSWORD", "")
    if password:
        ...
        if not (username_ok and password_ok):
            from fastapi import HTTPException          # :433 — локальный импорт
            raise HTTPException(...)
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:   # :436
        origin = request.headers.get("origin")
        if origin:
            expected = f"{request.url.scheme}://{request.url.netloc}"
            if not hmac.compare_digest(origin.rstrip("/"), expected.rstrip("/")):
                raise HTTPException(...)                # :441 — локальная переменная ОТСУТСТВУЕТ
```

`from fastapi import HTTPException` стоит **внутри** `if password:` и **внутри** `if not (username_ok and password_ok)`. Для Python это делает `HTTPException` локальной переменной всей функции; путь `:441` выполняется без этого импорта → **`UnboundLocalError`** → 500. Воспроизведено живьём (`raise_server_exceptions=False`):

| Запрос | `ADC_GUI_PASSWORD` | Ответ |
|---|---|---|
| `POST /api/projects`, **без** `Origin` | не задан | 422 (валидация тела — путь жив) |
| `POST /api/projects`, `Origin: http://127.0.0.1` (тот же origin) | не задан | **500** |
| `POST /api/projects`, `Origin: http://127.0.0.1:8765` (тот же origin) | не задан | **500** |
| `POST /api/projects`, `Origin: http://evil.example` | не задан | **500**, и **отказ не сработал** — исключение уходит в 500 |
| те же три случая с правильным паролем | задан | **500** во всех трёх |

Почему это high:

1. **Заявленная защита не реализована.** `docs/SECURITY.md` и `ARCHITECTURE.md` описывают Origin-проверку как действующий барьер от CSRF; фактически при наличии `Origin` защита не возвращает 403, а **падает**. Сейчас это «fail-closed» лишь по случайности (500 вместо 403), и стектрейс пишется в stderr сервера. Любая попытка «починить 500», убрав raise (а именно так выглядит минимальный фикс бага), **превращает этот путь в отсутствие защиты**.
2. **Косвенный признак: тесты это не ловят.** `tests/test_gui.py` (399 строк) не покрывает POST с `Origin`. Значит баг пережил 3 сборки и 185 зелёных тестов — то есть в приёмочном наборе нет ни одного теста на security-барьер, который документирован как действующий.
3. **Почему high, а не medium:** это или DoS-эффект для настоящего браузера (страница GUI не может сохранить проект при `Origin = same-origin` → продукт неработоспособен в GUI), или, после «наивного» фикса, полное отсутствие CSRF-защиты при включённом пароле; в обоих вариантах нельзя ни утверждать, аутентифицированность запросов, ни рассчитывать на SSRF/CSRF-границу. Medium я бы дал за «функция не работает», high — за «security-барьер, заявленный в документации, отсутствует, и это не заметно по тестам».

*Исправление:* вынести `from fastapi import HTTPException` на модульный уровень (он уже импортируется в `try`-блоке `webapp.py:25`, достаточно использовать тот) или хотя бы перед `if password:`; добавить в `tests/test_gui.py` по одному тесту на 403 (чужой `Origin`), 200 (свой `Origin`) и 401 (без пароля с паролем на сервере); в CI — `ruff --select F823` (`undefined-local`) / `pyflakes`, который ловит этот класс ошибок статически.

### G-03 [medium] `.env` пишется до `chmod 0600`: гонка прав и отсутствие отката

`cli.py:74-78` (`_write_env_settings`), используется и GUI (`webapp.py:1166`):

```python
path.write_text("\n".join(output).rstrip() + "\n", encoding="utf-8")   # :74 — файл создаётся с umask (обычно 0644)
try:
    path.chmod(0o600)                                                  # :76 — уже потом
except OSError:
    pass                                                               # :77-78 — молча оставляет широкие права
```

- Между `write_text` и `chmod` существует окно, в котором файл с ключом читаем всеми (`os.stat` в это окно показывает 644). На Linux другой локальный пользователь может открыть файл в этом окне и продолжить читать по уже открытому fd — `chmod` его не отзовёт.
- `except OSError: pass` — если `chmod` не удался (файловая система без прав, права каталога), сообщение об успехе всё равно будет: GUI отвечает «Настройки сохранены в .env с правами 0600» (`webapp.py:1171`), `adc setup` — молча. Ложное утверждение о состоянии безопасности.
- Причина в `_write_env_settings` (`cli.py:55-57`): `path.resolve()` + `write_text` не создаёт файл с ограниченными правами.

*Исправление:* писать через `os.open(path, os.O_WRONLY|os.O_CREAT|os.O_TRUNC, 0o600)` + `os.fdopen`, а для существующего файла — `os.chmod(0o600)` **до** записи; ошибку `chmod` не глотать, а выводить предупреждение в stderr/ошибку GUI и не утверждать «0600» в сообщении.

### G-04 [medium] Провайдер и `base_url` не валидируются в клиенте: возможно `ftp://` и произвольный хост

`OpenRouterClient.__init__` (`router.py:39-49`) проверяет только `provider ∈ {openrouter, omniroute}` и делает `self.base_url = base_url.rstrip("/")` — схема/хост не проверяются. Живьём:

```
base_url http://evil.example/v1 accepted: http://evil.example/v1
base_url ftp://x/v1            accepted: ftp://x/v1
```

Значит `ADC_OPENROUTER_BASE_URL` (или значение из `.env`) ведёт `Authorization: Bearer <ключ>` на любой хост; `ftp://` даст невнятную ошибку вместо явного отказа. Защищает только GUI-путь (`webapp.py:1004-1008`), который в `.env` легко обходится. Это уточнение S-08, но место проверки — клиент, а не UI.

*Исправление:* в `OpenRouterClient.__init__` и `OpenRouterTaskProxy.__init__`: `urlsplit(base_url)`; `scheme in {"http","https"}`, `netloc` без userinfo/query/fragment; для `http://` — warning «ключ будет отправлен по незашифрованному каналу»; разрешить `http://127.0.0.1`/`localhost` только для `omniroute`.

### G-05 [low] `ChatCompletions` без ограничения редиректов и проверки Content-Type

`openrouter_proxy.py:83-104` (`_upstream`) и `router.py:74-90` (`_request`) ходят через `urllib.request.urlopen`. `urllib` следует HTTP-редиректам (по умолчанию до 10), и заголовок `Authorization` сохраняется на первом hop. Малый, но реальный канал утечки ключа, если `base_url` указывает на хостовый сервис с открытым редиректом (связано с G-04). Дополнительно `Content-Type` ответа не проверяется — `json.loads` падает в 502, это корректно, но не отличимо от «сервер вернул не-LLM ответ».

*Исправление:* собственный `HTTPRedirectHandler`, разрешающий не более одного редиректа на тот же origin, для `/chat/completions` — без редиректов вообще.

### G-06 [low] Тестовые фикстуры с ключеподобными литералами

`tests/`: 16 литералов вида `sk-or-v1-<…>`, `sk-proj-<…>` (не секреты). Сканеры секретов в CI (gitleaks/trufflehog/detect-secrets) дают по ним алерты, и команда привыкает игнорировать алерты — это и есть «тихая» пропускная способность для реального ключа. Рекомендация из S-00 не выполнена.

---

## 4. Хорошая часть: что **осталось** сделано правильно (перепроверено в новой сборке)

1. **Секреты не логируются.** 0 путей, где ключ/заголовок/промпт попадают в лог; `LOG.exception` — только с `project_id`.
2. **Ключ не уходит в песочницу.** `secrets.token_urlsafe(32)` (`openrouter_proxy.py:69`), точное сравнение с `"Bearer " + token` (`:181-182`), модель фиксирована на задачу (`:217-222`), лимиты `max_tokens ≤ 8192`, тело 8 МБ, ответ 20 МБ, бюджетный резерв до вызова и «unknown usage» после неоднозначного ответа.
3. **Нет `shell=True` / `os.system` / `eval` / `exec` / `pickle` / `yaml.load`** в поставляемом коде: отсечено AST-проходом и grep (совпадения — только строковые константы детекторов `quality_and_privacy.py`, `departments_dev_it.py`).
4. **Все 20 `subprocess` — списки аргументов**, `shell=False` явно или по умолчанию (`git_workspace.py:49`, `opencode.py:114,187`, `cli.py:88,713`, `orchestrator.py:207`, scripts).
5. **SQL инъекций нет:** все значения — `?`-параметры; f-string только для литералов/allow-list (`webapp.py:225` — ключи из `allowed`-множества `:215-220`; `db.py:89` — DDL из кортежа констант; `orchestrator.py:53,329` — `?`-плейсхолдеры по длине списка; `budget.py:158`, `cli.py:759-763` — фиксированные фрагменты).
6. **Path traversal закрыт в 4 слоях**: `security.ensure_within_workspace` (`:7-11`), `git_workspace` (`safe_id` regex + проверка `.adc-worktrees`, `merge` commit по `^[0-9a-fA-F]{7,40}$`), `webapp._clean_filename` + выдача файлов (`:905-925`: блокировка `..`, скрытых, `PROTECTED_PATH_PARTS`, `SECRET_EXTENSIONS`, `.env`/`credentials.json`, `relative_to(root)`, размер ≤ 10 МБ — проверено: `GET /static/..%2fwebapp.py` → 404), `CompanyInstanceManager.validate_company_id` (`:266-295`: формат, `..`/`/`/`\`/NUL`, `relative_to(instances_dir)`, `candidate.parent == instances_dir`) и `resolve_workspace_file` (`:317-344`).
7. **Docker-песочница**: `--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, `--user uid:gid`, `--cpus 2 --memory 4g --pids-limit 256`, один rw-mount, env — явный allow-list (`opencode.py:174-186`).
8. **GUI**: loopback по умолчанию и отказ стартовать на внешнем интерфейсе без `ADC_GUI_PASSWORD` (`webapp.py:421-423`), Basic-auth на `hmac.compare_digest` (`:430-435`), `docs`/`redoc` выключены (проверено 404), статика — allow-list `app.css`/`app.js` (`:492-497`), CSP + `X-Frame-Options: DENY` + `nosniff` + `Referrer-Policy` (`:478-484`), ключ браузеру не возвращается (`/api/settings [200] | leaks key: False`), frontend без `eval`/`new Function`, все интерполяции через `esc()`.
9. **Compose**: `read_only`, `tmpfs /tmp noexec,nosuid,nodev`, `cap_drop: ALL`, `no-new-privileges`, non-root, без публикации портов.
10. **Документация честная в главном:** `docs/SECURITY.md:19-30` без прикрас перечисляет Docker daemon как границу доверия, отсутствие identity/RBAC, host-mode, невоспроизводимость сборки.

---

## 5. Оценка безопасности по сегментам

| Сегмент | Было | Стало | Почему |
|---|---|---|---|
| Секреты в артефакте | 5 | **8** | `.env`/`.env.example`/кэш убраны, реальных ключей нет; −1 за отсутствие `.env.example` и `.gitignore`, −1 за тестовые фикстуры |
| Гигиена конфигурации | 4 | **5** | `enabled=False` по умолчанию, нет смешивания ключей; но валидации ключа/URL нет, `.env` пишется до `chmod` |
| LLM-клиент и прокси | 7 | **7** | без регресса; base_url/редиректы (G-04, G-05) |
| Веб/GUI-периметр | 7 | **6** | Origin-guard не работает (G-02); Origin недоступен для `/api/baias/*` без пароля везде; CSP/auth/статика — хорошо |
| Sandbox исполнения | 7 | **7** | argv'ы/env/изоляция целы; образ не собирается (S-14) |
| Крипто хранилища клиентских ключей | 3 | **3** | S-05 воспроизведён; S-15 цел |
| Модель доверия `/api/baias/*` | 3 | **3** | 201 без пароля на loopback |
| Цепочка поставки | 4 | **4** | нет `.gitignore`/`.dockerignore`, digest, хэшей; `pydantic`/`fastapi` не в `dependencies` |
| Документация безопасности | 6 | **6** | честные остаточные риски, но `.gitignore`/`.env.example`/`Dockerfile.executor` описаны как существующие |

**Итоговая оценка безопасности: 5.5 / 10** (прошлая сборка 4.5/10).

- +1.0 — за закрытый блокер «`.env` в архиве» и чистый артефакт (0 кэша, 0 dot-файлов), −0.5 — за новые G-02 (работавший ранее… номинально — Origin-guard) и G-03 (гонка `chmod`), 0 — за отсутствие адресных security-фиксов.
- **Оценка применима к сценарию «один доверенный оператор, локальная машина, loopback, ключи только OpenRouter/OmniRoute, без клиентских ключей в `ClientKeyVault`».**
- В сценарии «публикуемая multi-tenant платформа» оценка **3.0 / 10**: S-05 + S-06b + G-02 вместе означают, что любой, кто получает `company.sqlite3`, расшифровывает клиентские ключи; а любой локальный процесс получает доступ к административному API без аутентификации, когда GUI запущен без пароля.

---

## 6. Чеклист «до публикации»

**P0 (блокирует публикацию как «безопасной»)**
- [ ] **S-05** — убрать литеральный fallback `company_ceo_and_api.py:774`; без `BAIAS_PLATFORM_MASTER_KEY`/`platform_secret` — либо отказ хранить клиентские ключи, либо авто-генерация секрета в файл `0600` вне `instances/` + предупреждение.
- [ ] **G-01** — вернуть `.env.example` (без секретов, `ADC_OPENROUTER_ENABLED=false`); исправить `STATUS_REPORT_RU.md:61`; починить `docker-compose.yml:9`.
- [ ] **G-02** — починить `HTTPException` в `access_guard` (`webapp.py:433-441`), добавить тесты 403/200/401 и `ruff F823` в CI.
- [ ] **S-01** — добавить корневой `.gitignore` (`.env`, `.env.*`, `!.env.example`, `*.pem`, `*.key`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/`, `.adc-data/`, `workspace/`) и `.dockerignore`.
- [ ] **S-02** — валидация ключа на «плейсхолдерность» (не-ASCII, пробелы, `ВСТАВЬТЕ`/`your_`/`REPLACE`) в `Settings.from_env()`/`Router`.

**P1 (до первой реальной эксплуатации)**
- [ ] **S-14** — вернуть `Dockerfile.executor` (иначе `SECURITY.md:9,27` описывает несуществующую защиту и `adc setup` падает).
- [ ] **S-04** — `_safe_error`: добавить `sk-[A-Za-z0-9_-]{8,}`, `sk-proj-`, `gsk_`, `AIza`, `DEEPSEEK_API_KEY=`; переиспользовать `SECRET_PATTERNS` из `quality_and_privacy.py`.
- [ ] **G-04** — валидация `base_url` в `OpenRouterClient`/`OpenRouterTaskProxy` (http/https, без userinfo, `http://` — warning; `ftp://` — отказ); **G-05** — без редиректов для `/chat/completions`.
- [ ] **S-06b** — `/api/baias/*`: либо явный статус «local admin only» + отказ подниматься, если GUI достигает сетевого интерфейса, либо минимальный admin-токен.
- [ ] **G-03** — `_write_env_settings` пишет через `os.open(..., 0o600)`, `chmod` до записи, ошибку не глотать.
- [ ] **S-08/S-12/S-06** — в GUI: предупреждение при нестандартном `base_url`, явное подтверждение для `ADC_OPENCODE_MODE=host`, второй фактор на «планировать → утвердить → запустить».
- [ ] **S-15** — заменить самописную схему на `cryptography.AESGCM` (или `Fernet`).
- [ ] **S-18** — `env_file` необязательным, секрет через `secrets:`; задокументировать, что ключ виден в `docker inspect`.

**P2 (перед публичным доступом)**
- [ ] **S-16** — `FROM python:3.12-slim@sha256:…`, `--require-hashes`, `pydantic` и `fastapi` в `dependencies`; `CHANGELOG` + sha256 артефакта в release notes.
- [ ] **S-07** — retry с экспоненциальным backoff на 429/503 + простой rate limiter на ключ/GUI.
- [ ] **S-10** — `validate_command` подключить или удалить.
- [ ] **S-17** — `--tmpfs /tmp:…,noexec`, `CMD ["gui", "--host", "127.0.0.1"]`.
- [ ] **G-06** — заменить ключеподобные литералы в тестах на `sk-or-v1-EXAMPLE…`; добавить в CI `gitleaks`/`detect-secrets`.
- [ ] `docs/SECURITY.md` — переписать под «BAIAS Startup Platform v1.0»: заголовок «0.4.2» (`:1`), нет ни слова про `/api/baias/*`, `ClientKeyVault`, `BAIAS_PLATFORM_MASTER_KEY`, пароль GUI.

---

## 7. Что **не** проверено (границы аудита)

1. Живой вызов OpenRouter/OmniRoute не выполнялся (нет ключей в артефакте; чужие бюджеты не расходуются). Соответственно `validate_api_key`, `available_models`, `_learn_price` проверены чтением, а не прогоном.
2. Docker-сборка образа и запуск контейнера не выполнялись (`Dockerfile.executor` отсутствует; daemon-операции — вне scope read-only аудита).
3. Тест-сьют отдельно не перегонялся (это t4/test-аудит); тезис «185 passed» принят из t1 и использован только как аргумент §3 (в наборе нет теста на Origin-guard).
4. Оценка риска «пользователь создаст `.env` руками» (G-01) — модельная, без пользовательского исследования; в §3 она помечена как условность.

## Приложение: как воспроизвести

```bash
cd /home/bazil/Документы/deepseek-harness/BAIAS/audit/_raw/security
bash repro.sh                    # 8 блоков проверок, без сети, значения секретов маскированы
cat security-evidence.txt        # сохранённый вывод прогона
```

Отдельно — типовые команды:

```bash
NEW=/home/bazil/Документы/deepseek-harness/BAIAS/audit/startup-platform/baias-platform
unzip -Z1 ~/Загрузки/BAIAS_Startup_Platform_v1.0.zip | wc -l                              # 92
unzip -Z1 ~/Загрузки/BAIAS_Startup_Platform_v1.0.zip | grep -ciE '(^|/)\.(env|git|docker)' # 0
grep -rInoE 'sk-[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9]{10,}|AIza[0-9A-Za-z_-]{20,}|AKIA[0-9A-Z]{16}' "$NEW" \
  | sed -E 's/(sk-|gsk_|AIza|AKIA)[A-Za-z0-9_-]{6,}/\1<MASKED>/g'
grep -rnE 'shell\s*=\s*True|os\.system\(' --include=*.py "$NEW/src" "$NEW/scripts" | grep -vE 'quality_and_privacy|departments_dev_it'
```
