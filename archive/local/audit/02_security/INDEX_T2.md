# A2 — Карта улик (секреты/API/изоляция/секретность)

Все утверждения отчёта `SECURITY_AUDIT.md` подтверждаются файлами из `_raw/`:

| # | Файл _raw/ | Что подтверждает |
|---|------------|------------------|
| 1 | `01_env_key_analysis.txt` | DEEPSEEK_API_KEY = 34 символа / 53 байта UTF-8, 19 кириллических символов, префикс `sk-`; .env.example == .env байт-в-байт; OPENROUTER_API_KEY пуст. Ключ — плейсхолдер. |
| 2 | `02_archive_hygiene.txt` | Нет `.gitignore`/`.dockerignore` в корне изданий; права `.env` = `-rw-r--r--` (0644); нет `.git`; есть `*.egg-info`; `Dockerfile.executor` отсутствует, но на него ссылаются `cli.py:83`, `docs/ARCHITECTURE.md:38`, `docs/SECURITY.md:27`, `docs/INSTALL_LINUX_RU.md:44`; в `SOURCES.txt` Dockerfile.executor отсутствует. |
| 3 | `03_client_key_vault.txt` | `ClientKeyVault` PBKDF2 100k итераций, ручной HMAC-SHA256-CTR keystream, HMAC-SHA256 MAC + compare_digest; fallback мастер-ключ `baias-default-platform-master-secret-v1.3-high-entropy` (company_ceo_and_api.py:786); `BAIAS_PLATFORM_MASTER_KEY` нигде в .env/compose не задан; `create_baias_router` вызывается без `platform_secret` (webapp.py:476). |
| 4 | `04_api_auth.txt` | 12 маршрутов `/api/baias/*`; ни Depends/Security, ни tenant-scoping; auth включается только при `ADC_GUI_PASSWORD` (по умолчанию отсутствует); Origin-check только для POST/PUT/PATCH/DELETE и только если заголовок Origin присутствует; CORS и rate-limit отсутствуют; `_handle_domain_error` возвращает `detail=str(exc)` для любого исключения, включая 500. |
| 5 | `05_isolation.txt` | `CompanyInstanceManager.validate_company_id` (258–295) + `SAFE_COMPANY_ID_RE`, `SAFE_FILENAME_RE`; никто не вызывает `chmod` для `instances/`/`company.sqlite3`. |
| 6 | `06_sandbox.txt` | `docker run --network none --read-only --cap-drop ALL --security-opt no-new-privileges:true`; Unix-сокет 0700/0600, `token_urlsafe(32)`; `container_base_url` для unix-режима = `http://127.0.0.1:43127/api/v1`, но внутри контейнера на 127.0.0.1:43127 никто не слушает — bridge (`scripts/opencode_proxy_bridge.py`) не включен в `docker run argv` и не известен образу; `Dockerfile.executor` отсутствует. |
| 7 | `07_pii.txt` | Паттерны PIIScrubber (ИНН/счёт/email/телефон/ФИО); нет СНИЛС/паспорта/карт; `PIIScrubber(...)` вызывается только в `/tools/privacy-scrub`; `restore()` никогда не вызывается; `mapping` — словарь `<TOKEN> → сырое значение` (обратимо). |
| 8 | `08_gui.txt` | loopback по умолчанию, Basic-auth только при `ADC_GUI_PASSWORD`, CSP, `/api/settings` не возвращает ключ; `_safe_error` редактирует ключи (deepseek/openrouter/bearer/sk-or-v1). |
| 9 | `09_vault_and_examples.txt` | `obsidian-git/data.json` — без токенов (ключи только интервалы); `workspace.json`, `data.json`, `_meta/sync.log` совпадают с `.gitignore` vault, но всё равно попали в архив; `leads.sample.csv` — синтетические домены `.invalid`. |

## Как читать

- Только чтение; сетевых вызовов к API не было; никакие секреты в отчёт полностью не записаны (только префикс, длина, вид символов).
- Все цифры (счётчики строк, имена функций) можно перепроверить через `grep`/`sed` по файлам `_raw/`.
