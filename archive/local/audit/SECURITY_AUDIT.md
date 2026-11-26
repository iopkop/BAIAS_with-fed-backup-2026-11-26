# BAIAS v1.0 DeepSeek Edition — Аудит безопасности

Задача: **t3 [security]** команды `baias-deepseek-audit`.
Аудитор: `security-auditor`. Дата: 2026-11-05.

## Объект и условия

| Параметр | Значение |
|---|---|
| Артефакт | `~/Загрузки/BAIAS_v1.0_DeepSeek_Edition.zip`, sha256 `44af61a5…4475add6c`, `unzip -t` OK |
| Распаковка | `/home/bazil/Документы/deepseek-harness/BAIAS/audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition` (корень далее обозначен как `<ROOT>`) |
| Вторая сборка | `audit/or-openrouter/…` — отличается от DeepSeek только `.env`, `.env.example`, `src/ai_dev_company/config.py` (см. t1); выводы по безопасности переносятся, различия отмечены отдельно |
| Метод | только **чтение** кода и запуск read-only проверок; живой вызов DeepSeek API **не выполнялся** (чтобы не расходовать чужой бюджет и не отправлять данные без согласия владельца ключа) |
| Маскирование | значения ключей в этом отчёте не приводятся; только длина, sha8, класс символов и путь |
| Сырые доказательства | `audit/_raw/security-evidence.txt` (маскированные выгрузки, инвентарь вызовов, результаты pytest) |

**Severity:** `blocker` — нельзя публиковать в таком виде; `high` — исправить до первой реальной эксплуатации; `medium` — исправить в ближайшем релизе; `low` — гигиена.

Ниже «строка» указывает на `<ROOT>/<файл>:<n>`.

---

## 0. Итог (кратко)

1. **Реальные API-ключи в архиве не найдены.** `DEEPSEEK_API_KEY` в `.env`/`.env.example` — это **не ключ, а плейсхолдер**, набранный кириллицей: `sk-` + «ВСТАВЬТЕ_КЛЮЧ_DEEPSEEK_СЮДА» (ASCII 15 симв., кириллица 19 симв., длина 34). `.env` и `.env.example` **побайтно идентичны** (sha256-16 `bf40ae3e5aa4e055`), `OPENROUTER_API_KEY` пуст. Сканер `sk-[A-Za-z0-9]{8,}` такой плейсхолдер не ловит — это одновременно и «хорошо» (ноль утечки), и **плохо** (CODEX: опечатка при замене создаёт вид «настроено»).
2. Тем не менее **`.env` не должен входить в публикуемый архив** (см. S-01): любой, кто распакует zip и впишет ключ, получит файл, который легко случайно перепаковать/закоммитить; в архиве также нет `.gitignore`.
3. **Хорошая часть:** секреты нигде не логируются, `shell=True`/`os.system`/`eval`/`exec` в поставляемом коде отсутствуют, внешние команды вызываются списками аргументов, SQL параметризован, код исполнения заперт в Docker с `--network none`, read-only rootfs, `--cap-drop ALL`, `no-new-privileges`, приём ключа изолирован от контейнера одноразовым proxy-токеном. Это заметно выше среднего для MVP.
4. **Главные риски:** (S-02) `.env` из архива **включает** интеграцию с DeepSeek (`ADC_OPENROUTER_ENABLED=true`) и подставляет плейсхолдер как «валидный ключ» — первая же проверка подключения молча уходит в сеть и падает с невнятной ошибкой; (S-03) вложения `original-materials/` содержат «архивный» `.pyc` с устаревшими модулями (`security`, `agents`, `recovery`, `omniroute_free`, `departments_*`), которых нет в исходниках — потенциальный маскировщик для будущей утечки/подмены; (S-05) `ClientKeyVault` шифрует клиентские ключи **захардкоженным мастер-ключом по умолчанию**; (S-06) `/api/baias/*` не имеет собственной авторизации (только общий Basic guard, который по умолчанию выключен на loopback).

---

## 1. Секреты и `.env`

### S-00 [info] `DEEPSEEK_API_KEY` — плейсхолдер, не секрет
`<ROOT>/.env:6`, `<ROOT>/.env.example:6`

- `decoded_len 34`, из них 15 ASCII (`sk-`, `_`, `DEEPSEEK_`) и 19 кириллических (`ВСТАВЬТЕ`, `КЛЮЧ`, `СЮДА`).
- `OPENROUTER_API_KEY` — пустая строка (`.env:7`).
- `.env` ≡ `.env.example` (оба 1787 байт, sha256-16 `bf40ae3e5aa4e055`), в т.ч. в исходном zip (`unzip -p` совпадает).
- В тестах встречаются **фейковые** ключи (`sk-or-v1-secretkeycompanyA9f2a…` и т.п. в `tests/test_company_ceo_and_api.py`, `tests/test_quality_and_privacy.py:241`) — явные заглушки, не секреты. Рекомендую всё же заменить их на `sk-or-v1-EXAMPLE…`, чтобы CI-сканеры не шумели.

**Вердикт:** утечки реального ключа нет. НО см. S-01/S-02 для гигиены и для того, чтобы публикация не вводила пользователя в заблуждение.

### S-01 [high] `.env` попал в публикуемый архив; `.gitignore` отсутствует
Файлы: zip-записи `BAIAS_v1.0_DeepSeek_Edition/.env`, `…/.env.example` (обе сборки).

- В архиве **нет `.gitignore`** на корневом уровне (есть только внутри `original-materials/…`, и он содержит `.gitignore` от шаблона `.pytest_cache`, а не правил проекта). `security.py`/`git_workspace.py` создаёт `.gitignore` только для **воркспейса проекта**, не для самого дистрибутива.
- `docs/SECURITY.md:12` утверждает, что «`adc setup` … устанавливает `0600` на `.env`» — верно для мастера/GUI (`cli.py:76`, `webapp.py:1178`), но **распакованный `.env` из zip приходит с правами зипа** (`rw-rw-r--`, 664) → до первого сохранения настроек ключ читается другими пользователями хоста.
- В архиве также лежат `src/ai_dev_company.egg-info/`, `src/**/__pycache__/*.pyc`, `tests/__pycache__/*.pyc`, `.pytest_cache/` — они не секретны, но это сигнал «паковали рабочую папку», а не чистый артефакт.

**Почему это важно:** пользователь, вписавший ключ в `.env`, при „пересоберите zip/отправьте коллеге“ или `git init && git add -A` гарантированно унесёт ключ с собой.

**Исправление:**
1. В zip включать **только** `.env.example`, `.env` — исключить (переименовать шаблон в `.env.example`, в инструкции писать `cp .env.example .env`).
2. Добавить корневой `.gitignore` (`/.env`, `/.env.*`, `!/.env.example`, `*.pem`, `*.key`, `__pycache__/`, `*.egg-info/`, `.pytest_cache/`, `.adc-data/`, `workspace/`).
3. В `_load_dotenv()` (`<ROOT>/src/ai_dev_company/config.py:6-22`) — предупреждать, если у `.env` права шире `0600` (или авто-`chmod 0600` при чтении).
4. Чистая сборка: `find . -name __pycache__ -prune -exec rm -rf {} +`, удалить `*.egg-info`, `.pytest_cache` перед упаковкой.

### S-02 [medium] Плейсхолдер принимается за рабочий ключ; «включение» интеграции по умолчанию
`<ROOT>/.env:6,8`; `<ROOT>/src/ai_dev_company/config.py:61-73, 90`

- `.env:8` задаёт `ADC_OPENROUTER_ENABLED=true`, а `config.py:61-73` вычисляет `api_key` из `DEEPSEEK_API_KEY` и не проверяет, что значение вообще похоже на ключ.
- Проверено запуском: `Settings.from_env()` → `router_provider=deepseek, openrouter_enabled=True, key_len=34, has_cyrillic=True`.
- `scripts/test_deepseek_live.py:62` явно ловит плейсхолдер (`api_key.startswith("sk-ВСТАВЬТЕ")`) и корректно пропускает сетевой тест — **но** остальные пути (`adc doctor`, `adc setup`, GUI «Проверить подключение», `router.validate_api_key()`) идут в сеть с кириллическим «ключом» и получают от API ошибку, которая не говорит «вы не заменили плейсхолдер».
- `_load_dotenv` валидирует только набор символов **ключа** (`config.py:17`), значение не проверяется; при этом значение с кириллицей попадёт в HTTP-заголовок `Authorization: Bearer …` (urllib выбросит `UnicodeEncodeError` или отправит мусор).

**Исправление:** в `Settings.from_env()` считать ключ непригодным, если он содержит не-ASCII, содержит пробелы или совпадает с маркером (`ВСТАВЬТЕ`/`your_`/`sk-...`), и выдавать actionable-сообщение; `ADC_OPENROUTER_ENABLED` в поставляемом `.env.example` ставить `false` (включится само при валидном ключе через `enabled_default`, `config.py:73`).

### S-03 [medium] `original-materials/` с посторонними `.pyc` внутри артефакта
`<ROOT>/original-materials/ai-dev-company-mvp-0.2/ai-dev-company/…`

- В подпапке лежит старая версия проекта и **`__pycache__`** c модулями, которых нет в текущих исходниках: `agents`, `security`, `recovery`, `omniroute_free`, `departments_fin_acc`, `departments_dev_it`, `webapp`, `approvals`, `company_ceo_and_api` (t1, `layout.txt`).
- Прямой утечки секретов в них не обнаружено, но `.pyc` — непрозрачный бинарный артефакт в дистрибутиве: сканеры секретов его не проверят, а расхождение «есть байткод — нет исходника» мешает воспроизводимости (см. также t5).

**Исправление:** вынести пример исторических материалов в отдельный архив **без** `__pycache__`, либо удалить папку из публикуемой сборки.

---

## 2. LLM-интеграция: ключ, логи, таймауты, валидация

### 2.1 Роутер `OpenRouterClient` — `<ROOT>/src/ai_dev_company/router.py`

| Свойство | Оценка | Комментарий |
|---|---|---|
| Передача ключа | ✅ | только заголовок `Authorization: Bearer`, `router.py:79-83`; ключ не в URL/квери |
| Логи ошибок | ✅ | `router.py:88-96` — в текст исключения попадает только код/тип ошибки, **не** заголовки и не тело запроса. В `router.py:268-273` в stderr печатается только бюджет, не промпт |
| Таймауты | ✅ | `urllib` `timeout=self.timeout_seconds` (`router.py:85`), по умолчанию 60 с |
| Ограничение ответа | ✅ | чтение ≤ 12 МБ (`router.py:86`) |
| Ретраи | ⚠️ `low` | явного retry нет, но есть каскад моделей маршрута (`router.py:246-301`). Для 429/503 нет backoff — на длинных runs серия быстрых отказов. Не retry-«взрыв», но и не экспоненциальная пауза |
| Rate limit | ⚠️ `low` | собственного rate limiter нет; косвенно ограничивают `ADC_MAX_PARALLEL_AGENTS` (до 16) и бюджет. Для публичного сервиса нужен лимит `RPS` на ключ/арендатора |
| Allow-list URL | ⚠️ `medium` | адрес шлюза свободно задаётся в `.env` (`ADC_OPENROUTER_BASE_URL`) и через GUI. Валидация в `webapp.py:1008-1011` требует `http(s)`, запрещает userinfo/query/fragment — но **разрешает произвольный хост и произвольный локальный `http://`**. Значит, ADMIN может перенаправить ключ на свой сервер — это ожидаемая гибкость, но не помешало бы предупреждение «нестандартный endpoint ≠ официальный, ключ будет отправлен туда» |
| Валидация ответа | ✅ | проверка, что ответ — dict, `choices[0].message.content` — строка (`router.py:303-341`); при отсутствии `usage` резерв **не** освобождается консервативно |
| Утечка ключа наружу | ✅ | ответ модели (`reply.text`) идёт в БД как `review_text`; проверки на «скинутый ключ» в модель — нет, но это допустимый residual risk (см. S-09) |
| `HTTP-Referer`/`X-Title` | ℹ️ | отправляются статические строки, не приватные данные (`router.py:82`) |

### 2.2 Прямое подключение DeepSeek — `<ROOT>/src/ai_dev_company/deepseek_direct.py`
- Только каталог моделей, цен и фабрика маршрутов; ключ через модуль **не проходит**, секретов нет. ✅
- Замечание `low`: цены — числовые константы (строки 17-18, 25-26). Для учёта бюджета это то, что нужно; но они захардкожены и устареют. Не безопасность, но финансовый риск (cм. t4/финансовый обзор).

### 2.3 Proxy для песочницы — `<ROOT>/src/ai_dev_company/openrouter_proxy.py` (407 строк)
Сильная часть решения:
- Реальный ключ **не покидает** процесс-оркестратор; контейнеру выдаётся `secrets.token_urlsafe(32)` (`:69`), проверка — точное сравнение `Authorization` (`:182-183`).
- Allow-list маршрутов: только `GET /api/v1/models[/…]` и `POST /api/v1/chat/completions` (`:189`, `:203`); PUT/DELETE → 405 (`:338-342`).
- Модель фиксирована на задачу (`:223-226`), лимит `max_tokens` ≤ 8192, тело ≤ 8 МБ, ответ ≤ 20 МБ.
- Preflight-резерв бюджета под локом, «unknown usage» блокирует дальнейшие вызовы задачи (`:244-257`, `:310-316`).
- **Логирование отключено целиком** (`:154-155`): промпты/ответы не пишутся. ✅
- Unix-сокет создаётся в `mkdtemp` c `0700`, сокет `0600` (`:344-349`); TCP-транспорт слушает только `127.0.0.1` случайного порта (`:351`).
- Риск `low`: в `do_GET` проверка «`..` not in path» (`:189`) — наивная, но защиту даёт `_upstream` (`:85-87`: путь обязан начинаться с `/api/v1/` и не содержать scheme/netloc), поэтому пробой на произвольный URL через socket невозможен.

### 2.4 Скрипт живой проверки — `<ROOT>/scripts/test_deepseek_live.py`
- Ключ читается из env/`.env` (`:61`), в stdout не печатается; в финальном сообщении `[ОШИБКА] {exc}` (`:98`) — **не** печатается сам ключ. ✅
- `:62` корректно детектирует плейсхолдер из `.env`. ✅
- ⚠️ `low`: при ошибке печатается текст исключения целиком; если в будущем код начнёт включать в исключение URL с ключом (сейчас не включает), это утечёт. Рекомендую прогонять через тот же `_safe_error`-фильтр, что в `webapp.py:99-105`.

### 2.5 Bridge — `<ROOT>/scripts/opencode_proxy_bridge.py`
- Слушает `("127.0.0.1", port)` только (`:112`), пробрасывает **только** `Authorization` и `Content-Type` (`:54-58`), не логирует (`:39-41`). ✅
- `low`: `port` из `ADC_PROXY_PORT` — env контейнера, ошибка парсинга обрабатывается (`:105-108`), но занятый порт даст `OSError` и падение без понятного сообщения; сам bridge ничего не авторизует (полностью доверяет loopback + токену upstream-proxy). Для `--network none` допустимо.

### 2.6 Логирование ключей/промптов — сводно
- `grep` по `logging/print` с фильтром ключей/промптов в `src/` и `scripts/` → единственное совпадение `cli.py:194` («API key не выводился…»). **Секреты не логируются.** ✅
- Ошибки GUI сохраняются в БД после `_safe_error()` (`webapp.py:99-105`): редактируются `*_API_KEY=…`, `Bearer …`, `sk-or-v1-…`. ⚠️ `low`: шаблон не покрывает обычный `sk-…` (DeepSeek), `sk-proj-…`, `gsk_…`, `AIza…` — **добавить** `sk-[A-Za-z0-9_-]{8,}` и `sk-or-v1-`, а также маскировать `raw_key` в сообщениях `ClientKeyVault`.
- GUI не отдаёт ключ браузеру (`webapp.py:939-940` — «Сохранён (значение скрыто)»), события аудита не содержат ключа (`webapp.py:1183-1186`). ✅

### 2.7 `.env` для docker-compose — `low`
`<ROOT>/docker-compose.yml:9` `env_file: [.env]` → **все** переменные `.env`, включая `DEEPSEEK_API_KEY` и `OPENROUTER_API_KEY`, попадают в окружение контейнера `adc` (а значит в `docker inspect`). Для сервисного контейнера это ожидаемо (он хозяин ключа), но:
- `docker inspect` на хосте покажет ключ в `Config.Env` — кто имеет доступ к Docker daemon, тот читает ключ (и так имеет root — `docs/SECURITY.md:21` это признаёт);
- контейнер `tests` `env_file` не использует — хорошо.
Рекомендация: использовать `secrets:`/`--env-file` с правами `0600` и не запускать `adc` сервис с ключом в env, если ключ нужен только для task-proxy (сейчас именно так и есть — прокси живёт в этом процессе, поэтому env неизбежен; минимум — задокументировать).

---

## 3. Выполнение кода и shell

### 3.1 Инвентарь внешних вызовов (поставляемый код)
Все 11 вызовов `subprocess` используют **список аргументов** и `shell=False` (явно или по умолчанию):

```
orchestrator.py:207  git -C <ws> show --format= --no-ext-diff HEAD      (элементы передаются как list)
opencode.py:54       docker image inspect <image>
opencode.py:114      opencode run … (host-режим, env whitelisted)
opencode.py:187      docker run … (list argv, без shell)
opencode.py:191      docker rm -f <container>
git_workspace.py:49  git <args> (id задачи санируется regex)
cli.py:88            docker build --file <dockerfile> --tag …
cli.py:714           git -C <ws> status --porcelain --untracked-files=all
scripts/smoke_gui.py:30  python -m ai_dev_company.cli gui …
scripts/opencode_proxy_bridge.py:119 opencode *argv
scripts/smoke_cli.py:33   python -m ai_dev_company.cli …
```
`os.system`, `eval(`, `exec(` — **0 вхождений** в поставляемом коде (совпадения есть только в детекторах `quality_and_privacy.py` и `departments_dev_it.py`). ✅

### 3.2 `git_workspace.py` — path/argument safety ✅ (с одной оговоркой `low`)
- `task_id` → `re.sub(r"[^a-zA-Z0-9_-]+", "-", …)[:64]` (`:101`), затем проверка, что worktree лежит внутри `.adc-worktrees` (`:106-108`).
- `merge_task_commit` проверяет `^[0-9a-fA-F]{7,40}$` (`:120`) — инъекция в аргументы git невозможна.
- `remove_task_worktree` отказывается удалять вне `.adc-worktrees` (`:136-138`) — защита от «удалить не то».
- `ensure_git_repository` сам добавляет в `.gitignore` проекта `.env`, `*.pem`, `secrets/` (`:10-37, 63`) и ставит `commit.gpgsign=false` (`:74`) — то есть HEAD-коммиты **без подписи** (это проектное решение, фиксируется здесь как факт `low`: attestation низкая).
- `low`: `_run` ловит `TimeoutExpired`, но не `OSError` — при отсутствии прав/сбое работает как исключение `subprocess` (не секьюрити-баг).

### 3.3 Docker-песочница исполнителя — `opencode.py:165-177` ✅ сильная
```
--network none --read-only --cap-drop ALL --security-opt no-new-privileges:true
--user <host_uid>:<host_gid> --cpus 2 --memory 4g --pids-limit 256
--tmpfs /tmp:rw,exec,nosuid,nodev,size=1g,mode=1777
-v <workspace>:/workspace:rw  --mount …socket_dir:/run/adc-proxy:ro
```
- env контейнера — **явный allow-list** (`:183-185`), родительский `os.environ` не передаётся; ключ не попадает.
- `OPENCODE_CONFIG_CONTENT` содержит только одноразовый токен (`:147-164`), агенты `adc_docs`/`adc_readonly` без bash, `adc_build`/`adc_qa` — с deny-правилами на `git push*`, `docker*`, `sudo*`, `su *`, `rm -rf *`.
- ⚠️ `medium` S-11: отказ `rm -rf *` — **шаблонный**; обходные формы (`rm -rf /workspace`, `find . -delete`, `python -c 'shutil.rmtree'`) не блокируются, но их цена — только содержимое смонтированного воркспейса (read-only rootfs, UID хоста → файлы хоста **пользователя** реально достижимы, т.к. `--user uid:gid` + rw-mount; вне воркспейса — нет).
- `low`: `--tmpfs /tmp:…,exec` — разрешает исполнение из `/tmp`; для сборки тестов удобно, но ослабляет `noexec`. Рекомендую `noexec` там, где не нужен.

### 3.4 Host-режим — `medium` S-12 (документированный, но по-настоящему опасный)
`opencode.py:71-121` — запуск `opencode` **на хосте**, без контейнера:
- есть отказ от `root` (`:79-80`) и whitelisting env (`:109-111`);
- **нет** ограничений записи: агент пишет куда захочет в пределах текущего UID; ключ защищён proxy (хорошо), но ключевое «безопасное ядро» продукта не действует;
- доступен переключением `ADC_OPENCODE_MODE=host` из GUI (`webapp.py:1107-1110`) — без отдельного подтверждения.
Рекомендация: в GUI — предупреждение + обязательный флаг `--allow-host-mode`/подтверждение в CLI; в `SECURITY.md` уже написано верно.

### 3.5 Path traversal
- `security.ensure_within_workspace` (`src/ai_dev_company/security.py:7-11`) — `resolve()` + сравнение родителей; вызывается в `opencode.py:65,90`. ✅
- `orchestrator.py:71-78` — проект внутри `workspace_root`, worktree внутри проекта. ✅
- `webapp.py:906-926` — выдача файлов: блокирует `..`, hidden, `PROTECTED_PATH_PARTS`, `SECRET_EXTENSIONS`, `.env`, проверяет `candidate.relative_to(root)`. ✅
- `ClientKeyVault`/`CompanyInstanceManager` (`company_ceo_and_api.py:266-344`) — строгий `SAFE_COMPANY_ID_RE`, запрет `..`/`/`/`\`/`\x00`, `relative_to(instances_dir)`, `SAFE_FILENAME_RE`, `relative_to(ws_dir)`. ✅ Продуманно.
- `low`: `_clean_filename` (`webapp.py:108-115`) — `re.sub(r"[^\w.() -]+", "_", …, flags=re.UNICODE)` пропускает **кириллические** и unicode-буквы; опасность низкая (файл кладётся в `data_dir/…`, имя не исполняется), но нормализация `unicodedata.normalize("NFKC")` была бы чище.

### 3.6 SQL-инъекции — `<ROOT>/src/ai_dev_company/db.py` и вызовы
Все `sqlite3`-запросы параметризованы; f-string'и встречаются только для **литералов**:
- `orchestrator.py:53,329` — только `?`-плейсхолдеры, повторяемые по длине списка. ✅
- `webapp.py:232` — имена колонок из **hardcoded** `allowed`-множества (`:216-221`). ✅
- `db.py:89` — DDL `ALTER TABLE tasks ADD COLUMN {name} {definition}` из кортежа констант (`:87`). ✅
- `budget.py:163`, `cli.py:764` — `query` строится из фиксированных фрагментов; проверить в t2 (корректность), по безопасности — ✅.
**Итог: SQL-инъекций нет.**

### 3.7 Автономность без approvals — `medium` S-06
- `orchestrator.run_task` (`:61-67`) требует **task-specific approved approval** для `medium/high/critical`, а `low`-задачи запускаются по команде пользователя. Это правильная модель «human-in-the-loop для риска».
- НО: `webapp.py:828-844` (`POST /api/projects/{id}/run`) запускает выполнение **без** дополнительного подтверждения, как только план «утверждён»; «утверждение плана» (`:799-826`) приходит **из того же HTTP-запроса**, без второго фактора. То есть при включённом GUI «план → утверждение → запуск» модели доступно автономное исполнение кода **за 3 HTTP-вызова**, если `ADC_GUI_PASSWORD` не задан (loopback). Это соответствует документированной модели, но в отчёте должно быть явно: **автономного запуска без оператора нет, но оператор — это любой, кто сидит за loopback-портом**.

### 3.8 `security.validate_command` — `low`
`src/ai_dev_company/security.py:13-20` — блокирует shell-операторы и проверяет basename против allow-list (`pytest,python,git`). Замечание: он фактически **не используется** в поставляемых путях исполнения (в `opencode.py` команды выполняет сам OpenCode-агент, а не этот валидатор). Либо подключить его к `adc_qa`-сценариям через `OPENCODE_CONFIG_CONTENT`, либо удалить, чтобы он не создавал ложного ощущения защиты.

---

## 4. Веб-приложение (`webapp.py` + `/api/baias/*`)

| Пункт | Статус | Строка |
|---|---|---|
| Bind по умолчанию | ✅ `127.0.0.1`, не loopback без `ADC_GUI_PASSWORD` → отказ | `:417-424`, `:1199-1205` |
| Basic auth | ✅ при заданном пароле, `hmac.compare_digest` | `:428-436` |
| Origin-проверка на POST/PUT/PATCH/DELETE | ✅ | `:437-442` |
| CSRF-токены | ⚠️ отсутствуют, но компенсируется Origin-проверкой **и** исключительно Basic-auth (не cookie-based) → классический CSRF маловероятен | — |
| CSP/anti-framing headers | ✅ | `:478-485` |
| docs/redoc | ✅ выключены | `:470` |
| Путь к статике | ✅ allow-list `app.css/app.js` | `:492-497` |
| Загрузка файлов | ✅ размер ≤ 20 МБ, суффиксы `.pdf/.txt/.md` | `:46-49` |
| Файловая выдача | ✅ см. 3.5 | `:906-926` |
| Инъекция SQL | ✅ | `:232` |
| Тайминги/утечка пользователя | ✅ пользователь сравнивается `compare_digest` | `:431` |
| Хранение `last_error` | ⚠️ `_safe_error` не ловит `sk-…` | `:99-105` |
| **`/api/baias/*` — без отдельной аутентификации** | ❌ `medium` (S-06b) | `:474-476`, `company_ceo_and_api.py:2096-2299`: `POST /api/baias/companies/{id}/keys` сохраняет RAW ключ клиента, `GET …/keys` отдаёт маску — доступно любому, кто прошёл общий Basic guard (или вообще без него на loopback) |

**S-06b [medium]** — API стартап-платформы по сути административный (создание компаний, привязка ключей, очередь задач, «ежемесячный цикл»), но не имеет ролей и не отличает оператора от арендатора. Если BAIAS заявляется как multi-tenant SaaS-основа (`docs/STATUS_REPORT_RU.md`, `SECURITY.md:29` честно пишет «нет production identity/ops слоя»), то до публикации нужно: либо явно позиционировать `/api/baias/*` как «local admin only», либо добавить per-tenant токен.

**S-13 [low]** — `_run_worker/start_run` запускают фоновые потоки с новым `_runtime()` на каждый запрос: создаёт **новые SQLite-соединения и объекты роутера** на каждый вызов (`:92-96`). Не секьюрити, но истощение ресурсов при флуде (без rate limit).

---

## 5. Контейнеризация (`Dockerfile`, `docker-compose.yml`)

### 5.1 `Dockerfile` (18 строк) — ✅ по большей части
- `USER appuser` (UID 10001) до `ENTRYPOINT` — **root не используется** (`:16`). ✅
- `COPY pyproject.toml README.md ./`, `COPY src`, `COPY tests`, `COPY docs`, `COPY examples`. `.env` **не** копируется. ✅
- `COPY tests` в прод-образ — ℹ️ лишний код (и `pytest` приходит из extra `all`); не секьюрити, но увеличивает surface.
- `low`: базовый образ `python:3.12-slim` **не закреплён digest'ом** — воспроизводимость/цепочка поставок (в `SECURITY.md:27` признано).
- `low`: `pip install --no-cache-dir ".[all]"` — без `--require-hashes`, версии из PyPI не пинованы (fastapi/uvicorn/... — `>=…,<…`).
- **`ENTRYPOINT ["adc"]` — без аргументов**; значит `docker run … adc` печатает `--help` и выходит. Запускать нужно `docker run … gui` — в отчёте стоит указать; для удобства добавить `CMD ["gui", "--host", "0.0.0.0"]` (после того, как решите вопрос порта).

### 5.2 `docker-compose.yml` — ✅ основа хорошая, `medium`: наружу ничего не открыто, но и не выставлено
- `user: ${HOST_UID}:${HOST_GID}` (`:8,33`) — non-root. ✅
- `read_only: true`, `tmpfs /tmp` с `noexec,nosuid,nodev`, `no-new-privileges`, `cap_drop: ALL`. ✅
- Порты **не** опубликованы — сервис `adc` сетевой доступ извне получить не может; но и `adc gui` внутри контейнера слушает `127.0.0.1` (по умолчанию) → из контейнера не достучаться. Профиль `manual` означает «не запускается просто так». Это безопасный дефолт, но инструкция по запуску GUI в Docker отсутствует — если она появится, нужен `ADC_GUI_HOST=0.0.0.0` + `ADC_GUI_PASSWORD` (иначе `create_app` откажется — что верно) и `ports: "127.0.0.1:8765:8765"` (с биндингом на loopback хоста).
- `./workspace:/workspace` — **bind-mount** каталога хоста в контейнер. ✅ безопасно только если каталог `workspace/` не содержит чувствительных файлов; `read_only: true` не распространяется на bind-mount. Задокументировать.
- `env_file: [.env]` — см. 2.7.
- `build.context: .` — в контекст попадает `.env` (его нет в `.dockerignore`, которого нет вовсе). При `COPY` он не копируется, но контекст шлётся демону — **`low`**: добавить `.dockerignore` (`.env`, `.git`, `__pycache__`, `*.egg-info`, `.pytest_cache`, `original-materials`).

### 5.3 Отсутствует `Dockerfile.executor` — `medium` S-14
`cli.py:83` идёт в `context / "Dockerfile.executor"`, который **в архиве отсутствует** (`find` пуст). Значит `adc setup` (без `--skip-build`), `adc executor-build` и `adc develop` после него не смогут собрать образ исполнителя → вся песочница из 3.3 фактически не активируется из коробки; а `SECURITY.md:27` ссылается на закрепление `opencode-ai@1.19.4` именно в этом файле. Пользователь, прочитав «Docker executor использует --network none…», получит `Dockerfile.executor not found`. Это не уязвимость, но это **разрыв между заявленной и реальной защитой** при публикации.

---

## 6. Шифрование клиентских ключей (`ClientKeyVault`) — `medium/high`

`<ROOT>/src/ai_dev_company/company_ceo_and_api.py:760-925`

**Что сделано хорошо:**
- ключ клиента не хранится в открытом виде, в API отдаётся только маска (`:784-795`, `:929-950`);
- аутентифицированное шифрование: PBKDF2-HMAC-SHA256 (100k), HKDF-подобное разделение enc/mac, HMAC-SHA256 «encrypt-then-MAC» с `compare_digest` (`:797-858`);
- контекст привязки: `company_id` в MAC-payload → перенос шифротекста между компаниями ломает тег.

**Находки:**
- **S-05 [high]** — `<...>/company_ceo_and_api.py:771-775`: если `BAIAS_PLATFORM_MASTER_KEY` не задан, используется **литеральная константа** `"baias-default-platform-master-secret-v1.3-high-entropy"`. Значит при дефолтной конфигурации любой, кто получил `company.sqlite3`, расшифрует клиентские ключи. Название «high-entropy» создаёт ложное ощущение безопасности.
  *Исправление:* при `platform_secret is None` и пустом env — **отказываться** работать в режиме хранения ключей (или генерировать случайный секрет и держать его в файле `0600` вне `instances/`), и документировать обязательность `BAIAS_PLATFORM_MASTER_KEY`.
- **S-15 [medium]** — `_xor_keystream` (`:808-823`) — самодельный HMAC-CTR поток + HMAC. Криптографически это работоспособная схема «Encrypt-then-MAC», но самописная реализация не должна проходить аудит: предпочтителен `cryptography.Fernet`/`AESGCM` (добавление одной зависимости).
- **`low`** — `store_key` требует только `len ≥ 6` (`:870`), нет ограничения «ключ одного провайдера не должен совпадать с платформенным»; `_known_masks_by_raw` держит **сырой ключ в памяти процесса** как dict-key (`:781, 916`) — оправдано для маскирования логов, но стоит заменить на hmac-хэш.

---

## 7. Прочее / цепочка поставок

- **S-16 [medium] целостность поставки:** в архиве нет подписи/хэша релиза, нет `CHANGELOG`, нет `requirements.txt` c пиннингом; `pyproject.toml` объявляет `pydantic` только транзитивно (через fastapi), хотя импортируется напрямую (`webapp.py:31`, `company_ceo_and_api.py:19`) — на чистой среде без `[gui]` импорт упадёт. Для безопасной установки рекомендуйте `pip install -e '.[gui]'` c `pip --require-hashes`.
- `low`: `top-level` пакета — `ai_dev_company`, версия `0.5.0`, при заявленной «BAIAS v1.0» — рассинхрон (не безопасность, но маркетинг: пользователь не может проверить, что «v1.0» = этот код).
- `low`: `requirements` не фиксирует `python-multipart` и т.п. — см. t5.
- Инструкция `ИНСТРУКЦИЯ_...md:71-77` прямо говорит «в корне уже лежит преднастроенный `.env`… вставьте ключ» — после S-01 это место нужно переписать на `cp .env.example .env`.
- `docs/SECURITY.md` описывает политику версии **0.4.2** (заголовок `:1`), а не 1.0/DeepSeek: нет ни слова про `router_provider=deepseek`, про `ClientKeyVault`, про `/api/baias/*`. Нужен раздел «DeepSeek Direct Edition: что меняется».

---

## 8. Что **уже** сделано правильно (не переделывать)

1. Секреты не логируются ни в одном найденном пути (`router`, `openrouter_proxy`, `webapp`, `cli`, `bridge`).
2. Ключ никогда не передаётся в песочницу: одноразовый `token_urlsafe(32)` + strict allow-list маршрутов/модели + бюджетный guard.
3. Нет `shell=True`, `os.system`, `eval`, `exec`, `pickle`, `yaml.load` в поставляемом коде.
4. Все `subprocess` — списки аргументов; git-аргументы из данных валидируются регуляркой.
5. SQL — только параметризованный; f-string'и — по константам/allow-list.
6. Пути валидируются `resolve()` + `relative_to()` в 4 местах; отдельный строгий валидатор `company_id`/имён файлов.
7. Docker-песочница: `--network none`, `read-only`, `--cap-drop ALL`, `no-new-privileges`, лимиты CPU/RAM/PID, non-root, один rw-mount.
8. GUI: loopback по умолчанию, отказ подниматься на сетевом интерфейсе без пароля, `compare_digest`, Origin-check, CSP/no-frame, скрытие `.env`/секретных расширений, маскирование ошибок.
9. Бюджет: консервативный «unknown usage» вместо ложной точности, резерв до вызова.
10. Честный `docs/SECURITY.md` с разделом «остаточные риски».

---

## 9. Сводная таблица находок

| ID | Sev | Находка | Файл:строка |
|---|---|---|---|
| S-00 | info | `DEEPSEEK_API_KEY` — кириллический плейсхолдер, не секрет; `.env` ≡ `.env.example` | `.env:6`, `.env.example:6` |
| S-01 | high | `.env` внутри публикуемого zip; нет корневого `.gitignore`; права зипа 664 | zip; `config.py:6-22`, `cli.py:76` |
| S-02 | medium | Плейсхолдер принимается за ключ; `ADC_OPENROUTER_ENABLED=true` в шаблоне | `config.py:61-73,90`; `.env:8` |
| S-03 | medium | `original-materials/` c чужими `.pyc` в дистрибутиве | `original-materials/…` |
| S-04 | low | `_safe_error` не маскирует обычные `sk-…`/`sk-proj-…`/`gsk_…` | `webapp.py:99-105` |
| S-05 | high | Fallback мастер-ключ хранилища ключей клиентов | `company_ceo_and_api.py:771-775` |
| S-06 | medium | «Утверждение плана» и запуск — из тех же HTTP-запросов без второго фактора | `webapp.py:799-844` |
| S-06b | medium | `/api/baias/*` без собственной авторизации/ролей | `webapp.py:474-476`; `company_ceo_and_api.py:2096-2299` |
| S-07 | low | Нет retry/backoff на 429/5xx, нет rate limiter на ключ | `router.py:246-301` |
| S-08 | medium | Произвольный `base_url` (в т.ч. `http://`) — ключ уйдёт на любой хост | `webapp.py:1008-1011`; `config.py:92` |
| S-09 | low | Ответ модели/дифф сохраняются в БД (`review_text`), нет скана на секреты в выводе LLM | `orchestrator.py:140-153, 216+` |
| S-10 | low | `validate_command` не используется в реальных путях исполнения | `security.py:13-20` |
| S-11 | medium | deny-правила OpenCode шаблонные (`rm -rf *`), обходимы внутри workspace | `opencode.py:155,160` |
| S-12 | medium | Host-режим (без контейнера) переключается из GUI без доп. подтверждения | `opencode.py:71-121`; `webapp.py:1107-1110` |
| S-13 | low | Нет rate limit на GUI; новый `_runtime()` на каждый запрос | `webapp.py:92-96` |
| S-14 | medium | `Dockerfile.executor` отсутствует → песочница не собирается из коробки | `cli.py:83-87` |
| S-15 | medium | Самописная криптосхема вместо `AESGCM/Fernet` | `company_ceo_and_api.py:797-858` |
| S-16 | medium | Нет `.dockerignore`, digest-пиннинга, хэшей зависимостей; `pydantic` не объявлен | `Dockerfile:1,11`; `pyproject.toml:11-17` |
| S-17 | low | `--tmpfs /tmp:…,exec` у исполнителя; `ENTRYPOINT ["adc"]` без `CMD` | `opencode.py:169`; `Dockerfile:19` |
| S-18 | low | `env_file: [.env]` → ключи видны в `docker inspect` | `docker-compose.yml:9` |

Итого: **2 high, 9 medium, 7 low, 1 info**; блокеров публикации уровня «реальный ключ в архиве» **нет**.

---

## 10. Чеклист «что сделать до публикации»

**Обязательно (P0)**
- [ ] Убрать `.env` из публикуемого архива; оставить только `.env.example`; инструкцию перевести на `cp .env.example .env` (S-01).
- [ ] Добавить корневой `.gitignore` и `.dockerignore`; вычистить `__pycache__/`, `*.egg-info/`, `.pytest_cache/` из zip (S-01, S-16).
- [ ] Убрать/перепаковать `original-materials/` без `.pyc` (S-03).
- [ ] `ClientKeyVault`: убрать хардкод fallback-секрета; без `BAIAS_PLATFORM_MASTER_KEY` — явный отказ (S-05).
- [ ] Проверить `.env.example`: `ADC_OPENROUTER_ENABLED=false`, `DEEPSEEK_API_KEY=` (пусто или `sk-REPLACE_ME` ASCII); валидировать ключ на «плейсхолдерность» в `config.from_env()` (S-02).

**До первой реальной эксплуатации (P1)**
- [ ] Вернуть `Dockerfile.executor` (иначе `SECURITY.md` описывает несуществующую защиту) — S-14.
- [ ] `_safe_error`: добавить `sk-[A-Za-z0-9_-]{8,}` и `sk-proj-`, `gsk_`, `AIza` (S-04); тот же фильтр — в `scripts/test_deepseek_live.py`.
- [ ] GUI: явное подтверждение для `ADC_OPENCODE_MODE=host`; предупреждение при non-default `base_url` (S-08, S-12).
- [ ] `/api/baias/*`: минимальный tenant-токен либо явная пометка «local admin only» + отказ, если отдалённый хост без пароля (S-06b).
- [ ] Настроить `.env`/секреты compose: `0600`, документировать, что ключ виден в `docker inspect` (S-18).
- [ ] Retry с backoff на 429/503 + простой rate limit (S-07).
- [ ] Заменить самописную криптосхему на `cryptography.AESGCM` (S-15), если допускается зависимость.

**Перед продакшном/публичным доступом (P2)**
- [ ] Пиннинг базового образа по digest, `--require-hashes` для Python-зависимостей (S-16).
- [ ] Обновить `docs/SECURITY.md` под v1.0/DeepSeek (заголовок 0.4.2, нет упоминания DeepSeek/BAIAS).
- [ ] `validate_command` — подключить или удалить (S-10).
- [ ] Ужесточить `--tmpfs /tmp` до `noexec`; добавить `CMD` в Dockerfile; закрепить `ports: 127.0.0.1:8765:8765` при документировании docker-GUI.
- [ ] Подготовить релизную подпись/контрольную сумму zip (sha256 в release notes) — у аудитора сейчас есть только локальный sha256.

---

## Приложение: как воспроизвести

```bash
cd /home/bazil/Документы/deepseek-harness/BAIAS/audit/_raw
cat security-evidence.txt            # маскированные значения, инвентарь вызовов, pytest
# 1) убедиться, что в .env нет реального ключа
python3 - <<'PY'
v=open('/home/bazil/Документы/deepseek-harness/BAIAS/audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition/.env','rb').read().split(b'\n')[5].split(b'=',1)[1].decode()
print(len(v), sum(1 for c in v if ord(c)>127), 'cyrillic chars -> placeholder')
PY
# 2) моделирование Settings.from_env()
cd /home/bazil/Документы/deepseek-harness/BAIAS/audit/baias-deepseek/BAIAS_v1.0_DeepSeek_Edition
/home/bazil/Документы/deepseek-harness/BAIAS/audit/.venv/bin/python -c "import sys;sys.path.insert(0,'src');from ai_dev_company.config import Settings;s=Settings.from_env();print(s.router_provider,s.openrouter_enabled,len(s.openrouter_api_key))"
# 3) инвентарь исполнения и SQL
grep -rnE "os\.system\(|shell=True|subprocess\." --include=*.py src scripts | grep -v quality_and_privacy
grep -rnE 'execute\(f"' --include=*.py src
```
