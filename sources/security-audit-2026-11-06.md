# A2. Аудит безопасности, приватности и гигиены архива

- **Объект:** `source_full/BAIAS_FULL_ALL_IN_ONE_2026-11-05/Version_2_DeepSeek_Direct_Edition` (основной), с перекрёстной проверкой `Version_1_OpenRouter_Edition` и `ObsidianVault-BAIAS`.
- **Дата:** 2026-11-06, режим — только чтение, без сетевых вызовов к API.
- **Сырые улики:** `audit/02_security/_raw/` (см. `INDEX_T2.md`).
- **Маскирование:** полные секреты в отчёт не пишутся — только префикс/длина/вид символов.

## 0. Итог в одну строку

Кодовая база местами заметно аккуратнее, чем в предыдущем аудите (score 5,1/10): границы путей, маскирование ключей в ответах и логах, `--network none`/`--cap-drop ALL` в `docker run`, CSP и Basic-auth в GUI, Basic-auth при не-loopback bind — реальные. Но **заявление «REST API `/api/baias/*` и `ClientKeyVault` готовы на 100%» не подтверждается**: в API нет ни аутентификации, ни авторизации по компаниям, а `ClientKeyVault` при штатном запуске шифрует ключи клиентов константным мастер-ключом из исходника.

**Оценка оси «безопасность»: 3,5/10** (см. §9). Ниже — 21 находка.

---

## 1. Гигиена архива и секреты (отдельный раздел, обязательный)

### 1.1. `DEEPSEEK_API_KEY` в `.env` — **плейсхолдер, не живой ключ** (SEC-01, severity: info / подтверждение)

Доказательство (метод: длина, вид символов, структура; полное значение не выводится):

| Признак | Измерение | Что это означает |
|---|---|---|
| Файл | `Version_2_DeepSeek_Direct_Edition/.env:6` | `DEEPSEEK_API_KEY=…` |
| Длина | **34 символа**, **53 байта** UTF-8 | UTF-8-байты не совпадают с длиной символов → в строке есть многобайтовые символы |
| Кириллица | **19 из 34** символов в диапазоне U+0400–U+04FF | Реальный ключ DeepSeek — ASCII `sk-` + base62; кириллица невозможна |
| `isascii()` | `False` | — |
| Структура | `ASCII:3('s'..'-') | KIRILLICA:8 | ASCII:1('_') | KIRILLICA:3 | ASCII:1('_') | KIRILLICA:4 | ASCII:1('_') | ASCII:8('D'..'K') | ASCII:1('_') | KIRILLICA:4` | Это не base62-хвост ключа, а осмысленные слова кириллицей между `_` |
| Уникальных символов | 21 из 34 | Состав типичен для текстовой заглушки, а не случайной строки |
| `OPENROUTER_API_KEY` (V2, строка 7) | длина **0** | Пусто |
| `Version_1_OpenRouter_Edition/.env:6` | `OPENROUTER_API_KEY` длиной **0** | Пусто |
| Сравнение с образцом | `.env` **побитово идентичен** `.env.example` в обеих версиях | `.env` — это скопированный шаблон, а не заполненный конфиг |

> **Вердикт:** 53-символьная запись в `DEEPSEEK_API_KEY` — это кириллический **плейсхолдер** (53 = байты UTF-8; 34 = символы). Живого секрета в `.env` **нет**. Тем не менее см. SEC-02 и SEC-03 — проблема в том, что `.env` попал в архив и что при поиске глазами «sk-…» без кириллицы легко спутать плейсхолдер с ключом.

### 1.2. `obsidian-git/data.json` — **токена нет** (проверено)

`ObsidianVault-BAIAS/.obsidian/plugins/obsidian-git/data.json` содержит только интервалы автосинхронизации (`autoSaveInterval`, `autoPushInterval`, `commitMessage` и т.п.). Ключей `token`/`password`/`username`/`email` нет. `obsidian_askpass.sh` — штатный скрипт плагина, который передаёт `$OBSIDIAN_GIT_ASKPASS_TOKEN` на `http://127.0.0.1:$OBSIDIAN_GIT_ASKPASS_PORT/askpass`; сам токен в файле отсутствует.

### 1.3. `_meta/` — данные не секретные, но это «мусор рабочего места»

`ObsidianVault-BAIAS/_meta/sync.log` и `_meta/sync-state.json` — журнал синхронизации и хеши файлов. Секретов нет; однако `.gitignore` vault **явно исключает** `_meta/sync.log`, `.obsidian/workspace.json` и `.obsidian/plugins/*/data.json` (строки 1, 4, 6) — и все три файла всё равно в архиве. То есть архив собирался не через `git archive` и не с учётом `.gitignore`.

### 1.4. Найдено в архиве: отсутствие `.gitignore`/`.dockerignore` в корне изданий (SEC-02, **high**)

- `find` по всему архиву: `.gitignore` есть **только** в `ObsidianVault-BAIAS/.gitignore`. В `Version_1_OpenRouter_Edition/` и `Version_2_DeepSeek_Direct_Edition/` — **ни `.gitignore`, ни `.dockerignore`, ни `.git`**.
- Следствие 1: `git add .` в распакованном издании **закоммитит `.env`**. `.env` — реальный файл (пусть сейчас с плейсхолдером), и пользователь по инструкции «Вписать свой API-ключ … в файл `.env`» (`ИНСТРУКЦИЯ_…:15`) вставит туда **живой ключ**, после чего первый же `git init && git add .` его опубликует.
- Следствие 2: `.dockerignore` отсутствует → `docker build` (Dockerfile: `docker-compose.yml`, `COPY tests ./tests`, `COPY docs ./docs`) **скопирует `tests/` в образ**. В `tests/test_company_ceo_and_api.py` живут литералы `sk-or-v1-…` (тестовые, не живые), но паттерн формирования образов с тестами внутри — источник будущих утечек; кроме того, в образ не попадает `.env` (хорошо), но отсутствие `.dockerignore` означает, что в контекст сборки уйдут и `workspace/`/`.adc-data/`, если пользователь создаст их рядом.
- Следствие 3: в дистрибутив попал `src/ai_dev_company.egg-info/` (6 файлов, включая `PKG-INFO` и `SOURCES.txt`) — артефакт `pip install -e`; в чистом релизе его не должно быть (утечки нет, но это признак «собрано у себя в песочнице и так отдано клиенту»).

**Ремонт (P0):** добавить в корень обоих изданий `.gitignore` (`.env`, `.env.*`, `!.env.example`, `*.pem`, `*.key`, `secrets/`, `.adc-data/`, `workspace/`, `*.sqlite3`, `__pycache__/`, `*.egg-info/`) и `.dockerignore` (`.env`, `.git`, `tests/`, `*.egg-info`, `workspace/`, `.adc-data/`). Удалить `src/ai_dev_company.egg-info/` из архива.

### 1.5. Права файлов `.env` — **0644, не 0600** (SEC-03, **medium**)

`stat`: `-rw-r--r-- bazil:bazil 1787 …/Version_2_DeepSeek_Direct_Edition/.env` (аналогично V1). Документация обещает: «`adc setup` сохраняет `.env` с правами `0600`» (`docs/INSTALL_LINUX_RU.md:53`) и даже **обложка GUI**: «Ключ … хранится в .env с правами 0600» (`web/index.html:236`). Но это обещание выполняется **только** если пользователь прошёл `adc setup`. В архиве `.env` приходит с 0644 — в многопользовательской системе другие локальные пользователи прочитают ключ, как только пользователь впишет его вместо плейсхолдера.

**Ремонт (P1):** инструкция должна содержать `chmod 600 .env` для тех, кто копирует `.env.example` вручную; лучше — добавить проверку прав при старте `Settings.from_env()` (warn/refuse при 0644 и непустом ключе).

### 1.6. Остальной архив — чисто по данным

- Файлов `*.db`, `*.sqlite3`, `*.pem`, `*.key`, `*.p12`, `*.zip`, `*.tar*`, `*.sql`, `*.bak` в архиве **нет**.
- `examples/leads.sample.csv` — синтетика: домены `.invalid` (`nordic-sensor.invalid`, `directory.invalid`), email `info@nordic-sensor.invalid` — ПДн нет.
- `ObsidianVault-BAIAS/.obsidian/workspace.json` содержит `lastOpenFiles` с именами личных заметок (в т.ч. «для сани ии это не вам.md», «Транскрипт допроса — BAIAS.md») — не секреты, но это личная переписка/черновики, попавшие в клиентский архив (SEC-04, **low**, данные — см. ниже).

### 1.7. Найдено ранее (секреты в коде)

`GENERIC_API_KEY_PATTERNS` (`company_ceo_and_api.py:100–106`) ловит `sk-…`, `or-…`, `ai-…`, `gsk_…`, `xai-…`. В `.py`-исходниках живых литералов нет; в `tests/` — тестовые `sk-or-v1-…` (не важны). В `src/ai_dev_company.egg-info/PKG-INFO` — README, дублирование не секретно.

---

## 2. ClientKeyVault (шифр, KDF, IV, MAC) — SEC-06/SEC-07

### 2.1. Что сделано правильно

| Свойство | Где | Оценка |
|---|---|---|
| PBKDF2-HMAC-SHA256, 100 000 итераций, `dklen=64` → 32 байта enc + 32 байта mac | `company_ceo_and_api.py:775, 809–818` | приемлемо для «KDF с солью», но **мастер-ключ слабый** (см. ниже) |
| Соль (16 байт) и nonce (16 байт) генерируются через `secrets.token_bytes` на каждый ключ | `:838–839` | ок |
| Шифрование — HMAC-SHA256-CTR-подобный keystream (Encrypt-then-MAC) | `:820–835` | самописный, но структурно верный; нет анализа сторонних библиотек |
| MAC: HMAC-SHA256 по `company_id|salt|nonce|ciphertext`, проверка через `hmac.compare_digest` | `:843–846, 861–868` | ок, AAD-привязка к компании присутствует |
| В БД пишется только `ciphertext_hex/auth_tag_hex/masked_key/key_fingerprint` | `:894–905`, `tests/test_company_ceo_and_api.py:167–200` | raw-ключ в БД не хранится |
| Маскирование в ответах API (`sk-or-…9f2a`) | `:795–807` | ок |
| `sanitize_log` с редактированием `Bearer …` и ключей из БД | `:1024–1062` | ок |

### 2.2. Критично: **константный fallback мастер-ключ** (SEC-06, **high**)

```python
# company_ceo_and_api.py:783-786
secret_source = (
    platform_secret
    or os.environ.get("BAIAS_PLATFORM_MASTER_KEY")
    or "baias-default-platform-master-secret-v1.3-high-entropy"
)
```

Почему это дефект, а не «happy default»:

1. `BAIAS_PLATFORM_MASTER_KEY` **не задан нигде**: нет в `.env`, `.env.example`, `docker-compose.yml`, `docs/*.md`. Пользователь, следующий инструкции, его не узнает.
2. GUI/API вызывает `create_baias_router()` **без** `platform_secret`: `webapp.py:476` `create_baias_router(_baias_settings.data_dir / "baias")`. Значит, при штатном запуске `ClientKeyVault` **всегда** работает с константой из исходника. Имя `…-high-entropy` — маркетинг: секрет публичен, он в открытом архиве.
3. Контекстуализация по `company_id` (`_derive_keys`, `:810`) ничего не спасает: `company_id` тоже публичен (он в URL API, см. SEC-08). Атакующий, получивший **любую** копию `company.sqlite3` (бэкап, `tar` каталога `.adc-data/baias/instances/`, ошибка в поставке — см. SEC-22) расшифрует все клиентские API-ключи **одним** известным паролем.
4. Тесты маскируют дефект: 3 из 4 конструкторов в `tests/test_company_ceo_and_api.py` (`:62, :162, :253`) подают явный `platform_secret=`, а fallback-ветка проверяется только косвенно (`:129`), без утверждения «без env мастер-ключ обязателен».

**Ремонт (P0):** `ClientKeyVault.__init__` должен `raise RuntimeError` при отсутствии `BAIAS_PLATFORM_MASTER_KEY`, а не подставлять литерал. Удалить строку `:786`. Добавить `BAIAS_PLATFORM_MASTER_KEY=` в `.env.example` с инструкцией «сгенерируйте `openssl rand -base64 32`», добавить в `docker-compose.yml` `secrets:`/`environment:`. Добавить тест `test_vault_refuses_without_master_key`.
**Миграция:** при откате SHA-256 от текущего значения служебным скриптом (или явное требование «перевыпустить клиентские ключи») — иначе данные в существующих инсталляциях станут нечитаемыми.

### 2.3. Шифр «свой» — SEC-07 (**medium**)

`_xor_keystream` — это ручной HMAC-CTR. Он корректный (нет параллельного повторного nonce, счётчик 64-битный, MAC покрывает всё), но:
- любой аудит/сертификация по 152-ФЗ/ИБ потребует либо соответствия ГОСТ (Кузнечик/Магма) для хранения ПДн в РФ, либо стандартного AEAD (AES-256-GCM / ChaCha20-Poly1305 из `cryptography`);
- в `PBKDF2` **фиксированное** число итераций 100 000 без параметра версии в записи ключа — рост итераций позже сломает расшифровку старых записей (нет `kdf_version`/`iterations` в схеме `api_keys`, см. `:393–405`);
- `sanitize_log` восстанавливает **все** raw-ключи компании в памяти ради замены (`:1029–1061`), т.е. расшифровывает весь vault в процессе логирования — расширяется поверхность (дамп процесса, core dump).

**Ремонт (P1):** `cryptography.hazmat.primitives.ciphers.aead.AESGCM` с `salt`/`nonce`/`aad=company_id`; либо `Fernet` с переупаковкой. Хранить `kdf_iterations` в таблице.

### 2.4. «Логирование» в `sanitize_log` лечит симптом, а не источник — SEC-15 (**medium**)

Функция существует и покрыта тестом, но `grep` по `src/` не находит ни одного её вызова вне тестов. Можно утверждать: **основной канал утечки ключа в логи — не закрыт, а «держится» на дисциплине разработчика**. При этом `_safe_error` (`webapp.py:99–105`) редактирует только `openrouter|deepseek_api_key=`, `bearer …`, `sk-or-v1-…` — ключи в формате `sk-…` DeepSeek, `gsk_…`, `sk-proj-…` через эту функцию **не** вычищаются.

---

## 3. API `/api/baias/*` — аутентификация, авторизация, CORS, rate limit — SEC-08…SEC-12

Всего **12 маршрутов** (`company_ceo_and_api.py:2142–2332`):

| # | Метод и путь | Чувствительность | Аутентификация | Авторизация по компании |
|---|---|---|---|---|
| 1 | `GET /modes` | низк. | нет | — |
| 2 | `GET /companies` | **все компании** | нет | — |
| 3 | `POST /tools/privacy-scrub` | обрабатывает ПДн | нет | — |
| 4 | `POST /companies` | создание | нет | — |
| 5 | `GET /companies/{id}` | **профиль, факты, артефакты** | нет | нет |
| 6 | `POST /companies/{id}/mode` | изменение режима | нет | нет |
| 7 | `POST /companies/{id}/keys` | **запись API-ключа клиента** | нет | нет |
| 8 | `GET /companies/{id}/keys` | **список ключей (маска + фингерпринт)+exec_ctx** | нет | нет |
| 9 | `POST /companies/{id}/tasks` | постановка задачи (verbatim_text) | нет | нет |
| 10 | `GET /companies/{id}/tasks` | **задачи всех отделов** | нет | нет |
| 11 | `POST /companies/{id}/assistant-cycle` | запуск месячного цикла (тратит бюджет компании) | нет | нет |
| 12 | `POST /pricing/quote` | публичная калькуляция | нет | — |

### SEC-08 — Нет аутентификации на `/api/baias/*` (**high**)

- `grep "Depends|Security|HTTPBearer|APIKeyHeader"` в `company_ceo_and_api.py` → **0 совпадений** внутри файла.
- Единственная защита — глобальная `access_guard` в `webapp.py:428–442`, но она **активна только если задан `ADC_GUI_PASSWORD`** (`if password:`), а этой переменной нет ни в `.env`, ни в `.env.example`, ни в `docker-compose.yml`. То есть по умолчанию **любой** локальный процесс/страница под `http://127.0.0.1:8765` может: перечислить компании, прочитать ключи, поставить задачу, запустить месячный цикл со списанием бюджета.
- `docs/SECURITY.md:29` это фактически признаёт («Не реализованы user authentication/RBAC»), но `ИНСТРУКЦИЯ_…:15` одновременно заявляет «REST API `/api/baias/*` — Готово (100%)». Противоречие в документации, а не «остаточный риск».

**Ремонт (P0):** добавить `Depends(require_api_key)` на роутер: `X-API-Key` из `BAIAS_API_KEY` (обязательно), `secrets.compare_digest`; без переменной — 503 на все 12 маршрутов, кроме `/modes` и `/pricing/quote`. Внести `BAIAS_API_KEY=` в `.env.example` с `openssl rand -hex 32`.

### SEC-09 — Нет tenant-scoping / IDOR (**high**)

`company_id` — единственный ключ доступа: `/companies/{id}` не проверяет, «принадлежит» ли он вызывающему, потому что вызывающий никак не идентифицирован. Даже после введения `X-API-Key` (одна платформенная константа) любой клиент с этим ключом прочитает **все** компании. Для multi-tenant SaaS это прямой IDOR.

**Ремонт (P0, после SEC-08):** добавить в `company_meta` владельца (`owner_id`/`api_key_hash`) и `Depends(current_tenant)` → `if company.owner_id != current.tenant: 404`. Начать с миграции схемы и обновления тестов `TestCompanyInstanceIsolation`.

### SEC-10 — CSRF-щель в Origin-check (**medium**)

`webapp.py:437–442`:
```python
if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
    origin = request.headers.get("origin")
    if origin:                       # ← только при наличии заголовка
        expected = f"{request.url.scheme}://{request.url.netloc}"
        if not hmac.compare_digest(origin.rstrip("/"), expected.rstrip("/")): …
```
- Если `Origin` **отсутствует**, проверка не выполняется. Простой `<form method=POST>` из чужой страницы обычно шлёт `Origin`, но `curl`, `fetch(..., {mode:'no-cors'})` при некоторых конфигурациях и старые клиенты — нет. Правильно: `if request.method in …: if origin != expected: 403` **без** `if origin`.
- Сравнение `origin` с `request.url.netloc` — при работе за reverse-proxy `netloc` может отражать внутренний адрес, а `origin` — внешний, что даст ложные 403 или, наоборот, с `Host`-инъекцией — ложные разрешения. Лучше фиксированный allowlist хостов.

**Ремонт (P1):** строгая проверка: запретить все state-changing методы без `Origin`/`Sec-Fetch-Site: same-origin`; allowlist `BAIAS_ALLOWED_ORIGINS`.

### SEC-11 — Нет rate-limit и размера тела запроса на `/api/baias/*` (**medium**)

`grep -rn "rate_limit|slowapi|Limiter|throttle"` по `src/` → **0**. При этом:
- `CreateCompanyRequest`, `EnqueueTaskRequest`, `BindKeyRequest` (`:2046–2090`) не имеют `max_length` на строковые поля (например, `verbatim_text: str = Field(...)`), поэтому `POST /companies/{id}/tasks` с 100 МБ телом пройдёт pydantic и запишется в SQLite;
- `POST /companies` не ограничен по числу компаний → DoS диска (`instances/<id>/company.sqlite3` + `workspace/`).

**Ремонт (P1):** middleware-лимитер (например, простой token bucket по IP + по tenant), `Field(..., max_length=20_000)` для текстовых полей, `UploadFile`/тело — ограничить `Content-Length` (у uvicorn `--limit-max-body`).

### SEC-12 — `_handle_domain_error` раскрывает `str(exc)` в 500-ответах (**low**)

`company_ceo_and_api.py:2129–2140`: для любого не-доменного исключения возвращается `HTTPException(status_code=500, detail=str(exc))`. Внутренние исключения SQLite (`sqlite3.OperationalError: unable to open database file '…/instances/foo/company.sqlite3'`) вернут абсолютный путь аргумента сервера. Мелкая разведка, но показательная.

**Ремонт (P2):** для 500 — `detail="internal_error"` + `X-Request-Id`; логировать с `LOG.exception`.

---

## 4. Изоляция компаний и path traversal — SEC-13, SEC-14

### 4.1. Базовые механизмы — сделано хорошо

`CompanyInstanceManager` (`:258–352`) — по одному `instances/<id>/company.sqlite3` и `instances/<id>/workspace/` на компанию. `validate_company_id`:
- `..`, `/`, `\`, `\x00`, префикс `.` — запрещены;
- `SAFE_COMPANY_ID_RE = ^[a-zA-Z0-9][a-zA-Z0-9_-]{1,62}$` (`:97`);
- `candidate.resolve().relative_to(self.instances_dir)` и `candidate.parent == instances_dir` — двойная защита от симлинков и вложенности.
Тест `test_path_traversal_protection_on_company_id_and_artifacts` (`tests/…:95–120`) покрывает 9 вариантов `company_id` и 5 — имени артефакта. **Эту часть можно считать закрытой.**

### SEC-13 — `instances/` и SQLite создаются умолчально-открытыми, без `chmod` (**medium**)

`mkdir(parents=True, exist_ok=True)` в `:264, 456, 457`, `sqlite3.connect(...)` — без `os.chmod(dir, 0o700)` и без `umask`. При системном `umask 022` каталоги получают 0755, а `company.sqlite3` — **0644**: любой локальный пользователь читает БД компании, из которой (после SEC-06) ключи расшифровываются известным мастер-ключом. Это цепочка «локальный юзер → все клиентские ключи».

**Ремонт (P0):** `os.makedirs(..., mode=0o700)` + `os.chmod`; для `company.sqlite3` — `os.umask` в момент создания либо `os.chmod(path, 0o600)`; добавить тест `test_instance_dir_mode_is_0700`.

### SEC-14 — `list_companies` проглатывает исключения и может «прятать» повреждённые инсталляции (**low**)

`:516–525`: `except Exception: continue` — повреждённая/недоступная компания молча исчезает из списка. Для аудита это значит, что нельзя отличить «нет компании» от «потеряна». Не дыра, но мешает расследованию инцидентов.

**Ремонт (P2):** возвращать `{"companies": [...], "broken": [...]}` с причиной, без `continue` без следа.

---

## 5. Песочница OpenCode / Docker executor — SEC-16, SEC-17

### 5.1. Что сделано хорошо (заслуживает фиксации как сильная сторона)

`opencode.py:165–177`:
```python
docker run --rm --init --name adc-opencode-…
  --network none
  --cpus 2 --memory 4g --pids-limit 256
  --read-only --cap-drop ALL --security-opt no-new-privileges:true
  --tmpfs /tmp:rw,exec,nosuid,nodev,size=1g,mode=1777
  --user {host_uid}:{host_gid}
  --env OPENCODE_CONFIG_CONTENT --env ADC_PROXY_SOCKET=… --env ADC_PROXY_PORT=43127
  --volume {workspace}:/workspace:rw
  --mount type=bind,source={proxy.socket_dir},target=/run/adc-proxy,readonly
  …
```
Плюс: отказ от запуска от `root` (`:130–132, :134–135`), `ensure_within_workspace` на workspace, `shell=False`, `--network none` и R/W только workspace. Прокси: `secrets.token_urlsafe(32)` (`openrouter_proxy.py:69`), проверка `Authorization: Bearer <token>` (`:182–183`), белый список путей `/api/v1/models…` и `chat/completions`, ограничение body (8 МБ) и response (20 МБ), каталог сокета 0700/сокет 0600 (`:345–349`), `shutil.rmtree` при `close()` (`:388–395`). `docker-compose.yml` не монтирует `docker.sock`. Это **существенно лучше**, чем в исходном прототипе.

### SEC-16 — **`Dockerfile.executor` отсутствует в архиве — образ песочницы собрать нельзя** (**high**)

- `cli.py:83` `dockerfile = context / "Dockerfile.executor"; if not dockerfile.is_file(): raise RuntimeError(...)`.
- `docs/ARCHITECTURE.md:38`, `docs/SECURITY.md:27`, `docs/INSTALL_LINUX_RU.md:44` утверждают, что «`Dockerfile.executor` фиксирует `opencode-ai@1.19.4` на `node:22-bookworm-slim`».
- `find . -iname '*Dockerfile*'` → только `./Dockerfile` (основной образ ADC) и `original-materials/…/Dockerfile`. В `src/ai_dev_company.egg-info/SOURCES.txt` `Dockerfile.executor` тоже отсутствует.
- Следствие: `adc setup` шаг 4 / `adc executor-build` **падают с ошибкой**; `ADC_OPENCODE_ENABLED=true` (а `adc setup` ставит `true`, `cli.py:185`) приводит к `available() == False` → задачи генерации кода не запускаются, либо всё уходит в `host`-режим, если его явно включили (`ADC_OPENCODE_MODE=host`), а host-режим **не изолирован** (`opencode.py:63–70`, честно написано в docstring, но это ловушка).
- Это одновременно «безопасность» (фактическая песочница = **недоставленный компонент**) и «что реализовано vs заявлено».

**Ремонт (P0):** добавить `Dockerfile.executor` (например `FROM node:22-bookworm-slim@sha256:<digest>`, `npm i -g opencode-ai@1.19.4`, `USER 10001`, `COPY scripts/opencode_proxy_bridge.py /opt/adc/bridge.py`), закрепить digest, добавить в `pyproject`-sdist (`MANIFEST.in`/`[tool.setuptools] package-data`), добавить CI-проверку `docker build --file Dockerfile.executor .`.

### SEC-17 — **Контейнер по контракту ходит на `127.0.0.1:43127`, но моста внутрь образа не кладут** (**medium**)

`openrouter_proxy.py:376–381`: при `transport="unix"` `container_base_url == "http://127.0.0.1:43127/api/v1"`. Внутри `--network none` контейнера `127.0.0.1:43127` — это собственный loopback контейнера; сервер там должен поднять `scripts/opencode_proxy_bridge.py`, который:
- не передаётся в `docker run` как команда;
- не известен `Dockerfile` (его нет);
- в `argv` нет `python /opt/adc/bridge.py &` или `ENTRYPOINT`-скрипта.

Т.е. даже при наличии образа OpenCode получит `ECONNREFUSED` на `127.0.0.1:43127`. Заодно: `OPENCODE_CONFIG_CONTENT` в `--env` — это переменная только с именем (`--env OPENCODE_CONFIG_CONTENT`), **значение внутрь контейнера не передаётся** (оно есть лишь в `child_env` родителя), а при передаче через `--env` значение было бы видно в `docker inspect` любому пользователю группы `docker` — лучше `--env-file` с 0600 или `--mount` конфига read-only.

**Ремонт (P1):** `ENTRYPOINT ["/opt/adc/executor-entrypoint.sh"]` в `Dockerfile.executor`, который поднимает bridge на 43127 и `exec opencode "$@"`; тест `test_docker_argv_contains_bridge`; конфиг — через `--mount type=bind,source=…/config.json,target=/tmp/opencode.json,readonly` + `OPENCODE_CONFIG=/tmp/opencode.json`.

---

## 6. PII / 152-ФЗ — SEC-18, SEC-19, SEC-20

### 6.1. Что есть

`PIIScrubber` (`quality_and_privacy.py:29–158`) — чистые regex-паттерны + контрольная сумма ИНН (`is_valid_inn_checksum`, `:77–92`, алгоритм ФНС корректен для 10 и 12 цифр). Покрыто: ИНН, расчётные/корр. счета (`40702|40802|40817|30101` + 15 цифр), email, телефоны РФ (+7/8), ФИО (полное с отчеством + инициалы), стоп-слова для ложных ФИО. Есть `restore()` для обратимой детокенизации.

### SEC-18 — **Покрытие в разы меньше заявленного** (**high**)

`ИНСТРУКЦИЯ_…:13` заявляет «Готово (100%) … ИНН, **СНИЛС**, **паспорта**, счета, телефоны, email, **карты**, ФИО». Фактически:
- **СНИЛС** (11 цифр с контрольной суммой, формат `123-456-789 00`) — **нет**;
- **паспорт РФ** (серия 2+2 и номер 6 цифр, `45 06 123456`) — **нет** (есть только `ITProjectPassport` — «паспорт ИТ-проекта», это другое);
- **банковские карты** (Luhn, 13–19 цифр) — **нет**;
- Даже ИНН ловится как «любые 10/12 цифр» при `strict_inn_checksum=False` по умолчанию (`:95`), т.е. ещё и переусердствует с суммами и номерами договоров.

**Ремонт (P0):** добавить `SNILS_PATTERN` (с проверкой контрольного числа), `PASSPORT_PATTERN` (с контекстом «паспорт/серия/выдан»), `CARD_PATTERN` (Luhn + BIN-префиксы 4/5/2), включить `strict_inn_checksum=True` по умолчанию, добавить тест-таблицу (`tests/test_quality_and_privacy.py` сейчас не проверяет СНИЛС/паспорт/карты). Обновить `ИНСТРУКЦИЯ_…:13` честно **до** исправления.

### SEC-19 — **PIIScrubber не подключён к конвейеру — 152-ФЗ фактически не работает** (**high**)

`grep "PIIScrubber("` по `src/` → **одно** место: `company_ceo_and_api.py:2159` — эндпоинт `POST /tools/privacy-scrub`. При этом:
- `service.create_plan`/`create_plan_from_ai` (`service.py`) отправляют `spec_text` в LLM **как есть**;
- `router._request` (`router.py:72–90`) формирует тело запроса к `api.deepseek.com` без фильтра ПДн;
- `opencode.py` передаёт `prompt` в контейнер без фильтра;
- в `.env` по умолчанию `ADC_ROUTER_PROVIDER=deepseek`, `ADC_OPENROUTER_BASE_URL=https://api.deepseek.com/v1` → **ПДн из ТЗ/CSV/выписок клиента уходят на серверы DeepSeek (КНР)**. Для 152-ФЗ (ст. 12 — трансграничная передача, ст. 18.1 — локализация) это не «остаточный риск», а отсутствие механизма.
- Обратная детокенизация `restore()` **никогда** не вызывается (`grep "\.restore("` → 0 вне определения) — т.е. «обратимость» существует только как мёртвый API.

**Ремонт (P0):** обернуть `router._request` (и прокси `openrouter_proxy`) в `PIIScrubber.scrub` с сохранением `mapping` в памяти процесса и `restore` на ответе, **плюс** запись факта скраббинга в аудит-лог проекта. Плюс явный конфиг `BAIAS_PII_EGRESS=block|scrub|allow` и запрет `allow` без самостоятельного acknowledgement при `provider=deepseek`. Это же закрывает утверждение «152-ФЗ — Готово (100%)».

### SEC-20 — Обратимая детокенизация хранит **оригинал** в открытом виде (**medium**)

`mapping[placeholder] = raw_value` (`:112`) — словарь «плейсхолдер → сырое значение». Если такой `mapping` когда-нибудь начнут сохранять (это естественный следующий шаг — «отдать клиенту отчёт с восстановленными данными»), оригинал ПДн окажется в JSON/SQLite рядом с обезличенным текстом, без шифрования. `ScrubResult` (`:24–27`) — именно это провоцирует. Для 152-ФЗ обратимая токенизация допустима, но хранение оригинала требует шифрования **и** изоляции (отдельная таблица, шифрование как в `ClientKeyVault`, TTL), а не `dict[str, str]` в памяти.

**Ремонт (P1):** `mapping` сделать `EncryptedMapping` (AES-GCM с ключом платформы), TTL 24 ч, хранить в отдельной таблице с аудит-логом; никогда не возвращать в API (`/tools/privacy-scrub` возвращает только имена токенов — это **правильно**, сохранить).

---

## 7. GUI — SEC-21

### SEC-21 — Найдено: базовый уровень GUI **заметно выше**, чем у API

- Bind по умолчанию `127.0.0.1` (`webapp.py:422`, `cli/webapp.main:1207`);
- При не-loopback bind без `ADC_GUI_PASSWORD` — **явный отказ старта** (`:423–424`) — правильное решение;
- Basic-auth с `hmac.compare_digest` (`:431–432`);
- CSP `default-src 'self'; script-src 'self'; style-src 'self'; … frame-ancestors 'none'` (`:484`), `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`;
- В `index.html` — ни одного инлайн-`<script>` (`<script src="/static/app.js" defer></script>`), CSP не ослабляется `'unsafe-inline'`;
- `/api/settings` не возвращает ключ: `"api_key_masked": "Сохранён (значение скрыто)"` (`:940`);
- `_safe_error` (`:99–105`) редактирует `…_api_key=…`, `Bearer …`, `sk-or-v1-…`.
- Документация (`docs/GUI_RU.md:58`) **честно** предупреждает: «HTTP Basic без TLS не защищает пароль».

Что можно улучшить (не находки-дефекты, а hardening):
1. Basic-auth — единственный слой; cookie-based сессии с CSRF-токеном были бы надёжнее (P2);
2. `ADC_GUI_PASSWORD` не упомянут в `.env.example` — оператор узнает о нём только из `docs/GUI_RU.md`. Добавить в `.env.example` с комментарием (P1);
3. `_safe_error` не редактирует `sk-…` (DeepSeek) и `gsk_…` — дополнить регулярку `(?i)\b(?:sk|sk-proj|gsk|xai|or)-[A-Za-z0-9_-]{8,}` (P2).

---

## 8. Сводная таблица находок

| ID | Severity | Где | Находка | Приоритет |
|---|---|---|---|---|
| SEC-01 | info | `.env:6` | `DEEPSEEK_API_KEY` = **34 символа / 53 байта UTF-8, 19 кириллических из 34**, префикс `sk-`; `.env` байт-в-байт == `.env.example`; V1-ключ пуст → **плейсхолдер, живого ключа нет** | — |
| SEC-02 | **high** | корень изданий | Нет `.gitignore`/`.dockerignore`; `.env` станет коммитом при `git add .`; `tests/` попадут в образ | P0 |
| SEC-03 | medium | `.env` (0644) | Права 0644 при документации «0600» | P1 |
| SEC-04 | low | `ObsidianVault/.obsidian/workspace.json`, `_meta/sync.log`, `plugins/obsidian-git/data.json` | Файлы, исключённые `.gitignore` vault, попали в архив; `lastOpenFiles` содержит имена личных заметок. Токенов **нет** | P2 |
| SEC-06 | **high** | `company_ceo_and_api.py:786`, `webapp.py:476` | Константный fallback-мастер-ключ `baias-default-platform-master-secret-v1.3-high-entropy`; `BAIAS_PLATFORM_MASTER_KEY` нигде не задан → все клиентские ключи шифруются публично известным секретом | P0 |
| SEC-07 | medium | `:775, 809–835`, схема `:393–405` | Самописный HMAC-CTR вместо AEAD; фиксированные 100k итераций без `kdf_version` в записи | P1 |
| SEC-08 | **high** | `company_ceo_and_api.py` (12 маршрутов), `webapp.py:428–442` | На `/api/baias/*` нет аутентификации; глобальная `access_guard` активна только при `ADC_GUI_PASSWORD`, которого нет в поставке | P0 |
| SEC-09 | **high** | все маршруты с `{company_id}` | Нет tenant-scoping → IDOR: любой вызов читает/меняет **любую** компанию | P0 |
| SEC-10 | medium | `webapp.py:437–442` | Origin-проверка срабатывает только если заголовок `Origin` присутствует; сравнение с `request.url.netloc` | P1 |
| SEC-11 | medium | `company_ceo_and_api.py:2046–2090` | Нет rate-limit и `max_length` на текстовых полях (`verbatim_text`, `initial_facts`, `raw_key`) → DoS диска/памяти | P1 |
| SEC-12 | low | `:2129–2140` | 500-ответы содержат `str(exc)` → утечка путей и внутренних сообщений | P2 |
| SEC-13 | medium | `:264, 456–457`, `connect_db` | Каталоги `instances/` и `company.sqlite3` создаются 0755/0644 — цепочка к SEC-06 (локальный пользователь → все ключи) | P0 |
| SEC-14 | low | `:516–525` | `except Exception: continue` в `list_companies` скрывает повреждённые инсталляции | P2 |
| SEC-15 | medium | `:1024–1062`; `webapp.py:99–105` | `sanitize_log` нигде не вызывается; `_safe_error` не редактирует `sk-…`/`gsk_…` | P1 |
| SEC-16 | **high** | `cli.py:83`; `docs/ARCHITECTURE.md:38`, `docs/SECURITY.md:27`, `docs/INSTALL_LINUX_RU.md:44` | `Dockerfile.executor` **отсутствует** → песочница не собирается; документация утверждает обратное | P0 |
| SEC-17 | medium | `openrouter_proxy.py:376–381`; `opencode.py:165–177` | Контейнер ожидает bridge на `127.0.0.1:43127`, но bridge в образ/команду не попадает; `OPENCODE_CONFIG_CONTENT` передаётся как имя без значения | P1 |
| SEC-18 | **high** | `quality_and_privacy.py:36–41`; `ИНСТРУКЦИЯ_…:13` | Нет СНИЛС, паспорта РФ, карт; `strict_inn_checksum=False` по умолчанию — покрытие сильно меньше «100%» | P0 |
| SEC-19 | **high** | `grep PIIScrubber` → только `:2159` | Скраббер не подключён к LLM/OpenCode-конвейеру; ПДн уходят на `api.deepseek.com`; `restore()` — мёртвый код | P0 |
| SEC-20 | medium | `:105–125`, `ScrubResult` `:24–27` | `mapping` хранит оригинал ПДн в открытом виде (`dict[str,str]`), нет TTL/шифрования | P1 |
| SEC-21 | info/low | `webapp.py:422–424, 431–432, 484, 940` | GUI: loopback по умолчанию, отказ bind без пароля, CSP без `unsafe-inline`, Basic-auth — **реализовано корректно** (улучшения — P2) | P2 hardening |
| SEC-22 | medium | `docs/SECURITY.md:29` vs `ИНСТРУКЦИЯ_…:15` | Документы противоречат друг другу: «нет user auth/RBAC» vs «REST API готов на 100%»; `docs/SECURITY.md` также версионирован «0.4.2» при README `0.5.0` | P1 (доки) |

**Итого: 21 находка**, из них **7 high**, **9 medium**, **3 low**, **2 info**. Каждая находка снабжена file:line (для SEC-02/SEC-16 файл — корень издания и Dockerfile.executor, но место в коде, ломающемся без файла, — cli.py:83; для SEC-04 — конкретные пути vault-файлов; SEC-22 — две строки документации).

---

## 9. Оценка оси «безопасность» — **3,5 / 10**

| Подось | Вес | Оценка | Обоснование |
|---|---|---|---|
| Секреты и гигиена архива | 15% | 4 | живого секрета нет (SEC-01 ✔), но `.env` 0644, без `.gitignore`/`.dockerignore` (SEC-02, SEC-03) |
| Аутентификация/авторизация API | 20% | 1 | 0 из 12 маршрутов защищены (SEC-08, SEC-09) |
| Шифрование секретов (vault) | 15% | 3 | правильная структура EtM, но константный мастер-ключ (SEC-06) и самописный шифр (SEC-07) |
| Изоляция компаний / path traversal | 10% | 7 | регулярки и `resolve().relative_to` сделаны и покрыты тестами; минус права (SEC-13) |
| Песочница исполнения кода | 15% | 4 | флаги `docker run` — образцовые, но `Dockerfile.executor` отсутствует и bridge не включён (SEC-16, SEC-17) |
| PII / 152-ФЗ | 15% | 2 | скраббер не подключён, покрытие меньше заявленного (SEC-18, SEC-19, SEC-20) |
| GUI / клиент | 10% | 7 | loopback, отказ bind без пароля, CSP, Basic-auth — сделано; мелочь — Origin-логика (SEC-10) |

> Взвешенно: 0,15·4 + 0,20·1 + 0,15·3 + 0,10·7 + 0,15·4 + 0,15·2 + 0,10·7 = **3,55**.

**Дельта к предыдущему аудиту (5,1/10 по системе):** по **безопасности** виден реальный прогресс в:
- `docker run` hardening (`--network none`, `--read-only`, `--cap-drop ALL`, `no-new-privileges`, отказ от root);
- защите путей (`SAFE_*_RE`, `relative_to`);
- маскировании ключей и `sanitize_log`;
- CSP/GUI-барьерах;
- честной фиксации рисков в `docs/SECURITY.md`.

Реальная деградация — **ужесточение заявлений в документации** (100% для API и 152-ФЗ, «шифрованное хранилище ключей»), при том что мастер-ключ константный, а у API нет ни аутентификации, ни tenant-scoping. Поэтому общая оценка снижается до **3,5/10**, а **не** растёт: достижения есть в «глубоком» слое (Docker/paths), но в «поверхностном» (кто имеет доступ к API/данным) — провал.

---

## 10. План исправлений

### P0 — до любого пилота с данными клиента (обязательно)

| # | Находки | Действие | Критерий приёмки |
|---|---|---|---|
| 1 | SEC-06 | `ClientKeyVault` бросает `RuntimeError` без `BAIAS_PLATFORM_MASTER_KEY`; удалить литерал `company_ceo_and_api.py:786`; добавить переменную в `.env.example` и `docker-compose.yml` | Тест: без env `ClientKeyVault(...)` падает; с env — шифрует/расшифровывает |
| 2 | SEC-08, SEC-09 | `X-API-Key` на роутер (`BAIAS_API_KEY`) + `owner_id` в `company_meta` и `Depends(current_tenant)` | `pytest` + `curl` без заголовка → 401; с ключом чужой компании → 404 |
| 3 | SEC-13 | `os.makedirs(mode=0o700)` и `os.chmod(company.sqlite3, 0o600)` | Тест `stat`-режимов |
| 4 | SEC-16, SEC-17 | Добавить `Dockerfile.executor` (digest-пин `node:22-bookworm-slim`, `opencode-ai@1.19.4`, entrypoint с bridge) | `docker build --file Dockerfile.executor .` проходит; `docker run … adc doctor` видит образ |
| 5 | SEC-18, SEC-19 | СНИЛС/паспорт/карты в `PIIScrubber`; `strict_inn_checksum=True`; скраббер в `router._request` и прокси | Тест: «СНИЛС 123-456-789 00», «паспорт 45 06 123456», карта Luhn → плейсхолдеры; egress-тест «ПДн не уходят» |
| 6 | SEC-02 | `.gitignore` + `.dockerignore` в корень обоих изданий; удалить `*.egg-info/` | `git status` не показывает `.env`; `docker build` не видит `tests/` |

### P1 — до первого клиентского контура

| # | Находки | Действие |
|---|---|---|
| 7 | SEC-03 | `chmod 600 .env` в инструкции + warn/refuse при старте, если ключ задан и права 0644 |
| 8 | SEC-07 | `AESGCM` из `cryptography`, `kdf_iterations`/`kdf_version` в `api_keys`, миграция |
| 9 | SEC-10 | Origin: запретить state-changing без `Origin`/`Sec-Fetch-Site`; allowlist `BAIAS_ALLOWED_ORIGINS` |
| 10 | SEC-11 | Rate-limit middleware + `max_length` на `verbatim_text`/`initial_facts`/`raw_key` + лимит тела |
| 11 | SEC-15 | Вызывать `sanitize_log` во всех местах логирования ошибок; расширить `_safe_error` (`sk-`, `sk-proj-`, `gsk_`, `xai-`, `or-`) |
| 12 | SEC-20 | `EncryptedMapping` (AES-GCM, TTL 24 ч) вместо `dict[str,str]`; никогда не отдавать в API |
| 13 | SEC-22 | Синхронизировать `docs/SECURITY.md` (версия 0.5.0), `ИНСТРУКЦИЯ_…:13,15` с фактом |

### P2 — технический долг

| # | Находки | Действие |
|---|---|---|
| 14 | SEC-04 | Пересобрать архив без `workspace.json`, `data.json`, `_meta/sync.log` |
| 15 | SEC-12 | 500 → `detail="internal_error"` + `X-Request-Id` |
| 16 | SEC-14 | `list_companies` возвращает `broken[]` |
| 17 | SEC-21 | Сессии с CSRF-токеном вместо чистого Basic; `ADC_GUI_PASSWORD` в `.env.example` |

---

## 11. Что по этой оси можно считать **объективно реализованным** (для сводного отчёта)

- `docker run --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true` — **есть**, `opencode.py:165–177`.
- Одноразовые токены прокси (`secrets.token_urlsafe(32)`), права 0700/0600 на сокет — **есть**, `openrouter_proxy.py:69, 345–349`.
- Отказ запуска от root — **есть**, `opencode.py:130–135`.
- Защита от path traversal (`SAFE_COMPANY_ID_RE`, `SAFE_FILENAME_RE`, `resolve().relative_to`) + тесты — **есть**, `company_ceo_and_api.py:258–352`, `tests/…:95–120`.
- Шифрование ключей с Encrypt-then-MAC и AAD по компании — **есть** (но мастер-ключ константный).
- GUI: loopback, отказ bind без пароля, CSP, Basic-auth, маскирование ключа в `/api/settings` — **есть**, `webapp.py:422–424, 431–432, 484, 940`.
- PIIScrubber для ИНН/счёт/email/телефон/ФИО — **есть** как библиотека; **не подключён** к конвейеру; СНИЛС/паспорт/карты **отсутствуют**.
- Аутентификация/tenant-scoping `/api/baias/*`, rate-limit, `.gitignore`/`.dockerignore`, `Dockerfile.executor`, bridge в контейнере — **отсутствуют**.

---

*Файл подготовлен в рамках A2 (только чтение). Сырые улики: `_raw/01_env_key_analysis.txt` … `_raw/09_vault_and_examples.txt`. Полные значения секретов в отчёт и в улики не записывались.*
