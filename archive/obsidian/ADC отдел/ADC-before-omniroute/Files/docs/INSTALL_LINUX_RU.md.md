---
project: "ADC-before-omniroute"
file: "docs/INSTALL_LINUX_RU.md"
lang: "markdown"
size: 17144
lines: 224
mtime: "2026-10-26T16:50:44.000Z"
sha256: e9ba0be864ae7a63
tags:
  - project/ADC-before-omniroute
  - lang/markdown
generated: true
---
# docs/INSTALL_LINUX_RU.md

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `docs/INSTALL_LINUX_RU.md`

````markdown
# Установка и запуск AI Dev Company на Linux

Инструкция для Debian/Ubuntu. Это локальная бета AI Dev Company; перед использованием новых внешних интеграций проверьте `adc doctor` и актуальный отчёт тестирования.

## 1. Системные зависимости

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git ca-certificates
```

Установите Docker Engine и Compose plugin согласно официальной инструкции для вашего дистрибутива. Выполняйте оркестратор от обычного пользователя, не от `root`. Пользователь должен иметь возможность вызывать Docker; помните, что право управлять Docker предоставляет очень широкие привилегии над хостом.

## 2. Python-пакет

Распакуйте обновлённый архив и перейдите в корень репозитория `ai-dev-company`:

```bash
python3 --version  # требуется >=3.11
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[all]'
cp .env.example .env
chmod 600 .env
mkdir -p .adc-data workspace backups
chmod 700 .adc-data
adc --help
pytest -q
python scripts/smoke_cli.py
```

SQLite хранится в `.adc-data/adc.sqlite3`, рабочие проекты — в `workspace/`. Каталоги можно поменять через `ADC_DATA_DIR` и `ADC_WORKSPACE_DIR`. Не помещайте секреты в рабочие ТЗ, CSV, README, git commit, названия задач и prompts.

## 3. Подключить OpenRouter

```bash
adc setup
```

1. Вставьте OpenRouter API key в скрытый интерактивный запрос. Не добавляйте ключ в аргументы команды, историю shell или Git.
2. AI Dev Company проверит авторизованный каталог моделей. При ошибке ключ в `.env` не записывается.
3. Выберите точный ID модели с опубликованной ценой и явной поддержкой `tools`. Это нужно OpenCode для вызова разрешённых инструментов; chat-only модели не будут предложены. `adc setup` настроит первоначальные маршруты ролей и OpenCode.
4. Подтвердите сборку Docker executor image. Сборка использует `Dockerfile.executor`.
5. После настройки проверьте состояние:

```bash
adc doctor
adc models --limit 20
adc budget
```

`adc setup` сохраняет `.env` с правами `0600`. Если Docker ещё не настроен, используйте `adc setup --skip-build`, подготовьте Docker, затем `adc executor-build` и `adc doctor`.

Для экономии на старте выставлены `ADC_MONTHLY_BUDGET_USD=100`, `ADC_DAILY_BUDGET_USD=5`, `ADC_OPENCODE_RESERVE_USD=0.50`. Замени их на собственные пределы до первой задачи и выстави отдельные лимиты в OpenRouter. Уменьшение стоимости в локальном учёте не гарантирует такую же сумму реального provider charge.


## 4. Веб-интерфейс (GUI)

После установки пакета с extra `all` или `gui` запустите интерфейс:

```bash
adc gui
# либо
adc-gui
```

Откройте `http://127.0.0.1:8765`. Для проверки живого локального запуска без внешнего API:

```bash
python scripts/smoke_gui.py
```

GUI использует существующие сервисы ADC и ту же SQLite-базу. Он поддерживает создание проектов из обычного описания и PDF/TXT/Markdown, просмотр извлечённого текста, черновика ТЗ/плана, утверждение плана, согласования, выполнение разрешённых задач через OpenCode, мониторинг событий и настроек. Анализ AI CEO и проверка API могут расходовать OpenRouter бюджет. PDF OCR не реализован; сканированные документы будут помечены «Требуется OCR». Смотрите подробное руководство [GUI_RU.md](GUI_RU.md).

По умолчанию bind — `127.0.0.1`. Не выставляйте приложение открыто в интернет. При удалённом доступе обязательны `ADC_GUI_PASSWORD` и HTTPS через защищённый reverse proxy или VPN; HTTP Basic без TLS не обеспечивает конфиденциальность пароля.

## 5. Поручить проект AI CEO

Можно передать готовый файл ТЗ (PDF/TXT/Markdown) или обычный язык. Если ТЗ уже подготовлено:

Создайте markdown-файл с реальным ТЗ, критериями приёмки, ограничениями, стеком и проверками, которые должны пройти. Избегайте секретов и production-credentials.

```bash
cat > requirements.md <<'EOF'
Название: Example App
Цель: ...
Функциональные требования:
- ...
Критерии приёмки:
- ...
Ожидаемый стек и ограничения:
- ...
Проверки и команда запуска:
- ...
EOF

adc develop --name example-app --spec ./requirements.md --yes
```

Если есть только идея продукта, сначала сформулируйте её в нескольких предложениях. ADC попросит AI CEO подготовить черновик ТЗ, сохранить его, а затем составить план:

```bash
adc develop --name example-app --brief "Создай локальный API для заметок с SQLite, тестами и README"
# Или для многострочного brief:
adc develop --name example-app --brief-file ./product-idea.md
```

Оба варианта без `--yes` только создают техническое задание/план. Выполнение начинается отдельным явным запуском после просмотра плана. Если генерация ТЗ прервалась, исходный brief остаётся в `workspace/<project-id>/input/brief.md`, и можно повторить `adc spec-generate <project_id>`.

`develop` создаёт изолированный workspace с Git, вызывает модель AI CEO через OpenRouter, валидирует индивидуальный план с зависимостями, сохраняет его и при `--yes` запускает готовые low-risk задачи. Опускание `--yes` означает планирование без начала выполнения:

```bash
adc develop --name example-app --spec ./requirements.md
```

Каждая задача получает ID. Проверьте план и состояния:

```bash
adc status <project_id>
adc agents <project_id>
adc audit <project_id>
```

Задачи medium/high/critical требуют отдельного task-specific approval. `--yes` не обходит это правило. Посмотрите pending approvals и после изучения причины одобрите ровно соответствующую запись:

```bash
adc approvals <project_id>
adc approve <project_id> <approval_id> --by "operator"
adc run-ready <project_id> --yes --max-tasks 8 --reserve-usd 0.50
# Опционально — до двух независимых задач одновременно в Git worktrees:
adc run-ready <project_id> --yes --max-tasks 8 --reserve-usd 0.50 --parallel-workers 2
adc status <project_id>
adc budget
```

`run-ready` выполняет задачи, у которых завершены зависимости и есть нужные одобрения. По умолчанию — последовательно. При `--parallel-workers N` независимые готовые задачи запускаются в отдельных Git worktrees; после успешной задачи commit вливается в основную ветку. Конфликты автоматом не разрешаются; worktree сохраняется для ручной инспекции. При ошибке downstream-задачи остаются заблокированными незавершённой зависимостью. Исполнение повторного плана не перезаписывает историю.

После того как человек вручную проверил/объединил конфликтующие изменения, можно записать это решение в аудит, если основной checkout чистый:

```bash
adc task-resolve <project_id> <task_id> --by "operator" --reason "Reviewed diff, resolved merge and verified acceptance criteria"
```

Эта команда **не тестирует код вместо человека** — она записывает явную human attestation с именем оператора и причиной. Не вызывайте её, пока не проверили изменения и критерии приёмки.

## 6. Команды обслуживания

```bash
adc status <project_id>
adc audit <project_id>
adc approvals <project_id>
adc budget
adc backup --output ./backups/adc.sqlite3
adc restore --backup ./backups/adc.sqlite3 --confirm
```

Восстановление перезаписывает текущую базу; `--confirm` обязателен. Для регламентного процесса см. [BACKUP_RESTORE_RU.md](BACKUP_RESTORE_RU.md).

## 7. Границы сетевой изоляции

OpenCode запускается в отдельном Docker-контейнере с `--network none`; только локальный loopback-bridge открывает узкий доступ к временному host-side Unix-socket proxy. Proxy может обращаться только к выбранной OpenRouter модели и API путям списка моделей/Chat Completions, проверяет временный токен, предоценивает расход и ограничивает `max_tokens`.

Следствия:

- ключ OpenRouter не передаётся в окружение OpenCode или в контейнер;
- рабочий контейнер не имеет произвольного исходящего доступа к интернету, другим хостам и Docker API;
- агент не сможет автоматически скачивать внешние npm/pip/apt зависимости из изолированного контейнера. Не обходите это включением unrestricted network. Подготовьте и проверьте зависимости отдельно/в утверждённом образе либо проектируйте отдельный безопасный процесс подготовки зависимостей;
- единственный RW bind mount — workspace конкретного проекта; proxy socket подключён read-only; root filesystem контейнера — read-only;
- timeout отменяет контейнер, но сетевой запрос, уже принятый провайдером, может иметь неизвестный расход — соответствующий резерв удерживается консервативно.

Пока не включайте обычный host-mode executor для реальной работы. Настройка `ADC_OPENCODE_MODE=host` существует только как явный legacy/debug путь и менее безопасна. В стандартной настройке применяется Docker.

## 8. Docker Compose для ручного CLI/тестов

Compose — необязательная возможность запустить CLI вручную или проверить тесты в контейнере. Он не используется как автономный scheduler/worker и не предоставляет доступ к Docker socket внутри `adc` контейнера (так и задумано). Рекомендуемый контур coding execution — оркестратор на хосте вызывает одноразовый Docker executor.

```bash
export HOST_UID="$(id -u)" HOST_GID="$(id -g)"
docker compose --profile manual run --build --rm adc --help
docker compose --profile test run --build --rm tests
```

В среде подготовки этот Docker Compose не был реально запущен; приведённые команды предназначены для проверки на вашей целевой машине.

## 9. Обновить / устранить merge-конфликт

При результате `merge_conflict` посмотрите audit и путь сохранённого worktree:

```bash
adc audit <project_id>
git -C "workspace/<project_id>" worktree list
```

Сравните commit/файлы в указанном worktree с основным checkout, вручную перенесите нужные изменения, запустите соответствующие проверки и создайте commit. Не используйте `task-resolve`, пока основной checkout не чистый и критерии приёмки не проверены. Не удаляйте worktree принудительно, пока не сохранили нужные изменения.

## 10. Повторить проверки

```bash
pytest -q
python scripts/smoke_cli.py
python -m compileall -q src tests scripts
adc doctor
```

`adc doctor` без `--no-network` может отправить запрос к каталогу OpenRouter для проверки ключа и маршрутов. `adc doctor --no-network` пропускает живой API-запрос. Документы и фактические результаты — [STATUS_REPORT_RU.md](STATUS_REPORT_RU.md).


## Первое сквозное испытание

Подготовленное ТЗ для безопасного smoke-проекта без сторонних зависимостей: `examples/first_live_project_spec.md`. После успешной конфигурации выполни сначала только планирование и проверь задачи:

```bash
adc develop --name adc-first-live-smoke --spec ./examples/first_live_project_spec.md
adc status adc-first-live-smoke
adc approvals adc-first-live-smoke
```

После ручной проверки плана запусти допустимые задачи командой `adc run-ready adc-first-live-smoke --yes --max-tasks 8 --reserve-usd 0.50 --max-retries 1`. Это будет реальный живой тест только на машине, где OpenRouter, Docker и OpenCode действительно подключены; локальные unit-тесты с заглушками его не заменяют.

## Аварийное восстановление и неизвестные расходы

Если процесс ADC аварийно прервался и оставил старые `running`-задачи, сначала убедись, что все процессы ADC для проекта остановлены. Затем запусти `adc recover <project_id> --older-than-minutes 60 --by "operator" --confirm`. Задачи будут помечены `failed`, а старые pending-резервы — `unknown`; автоматического повторного запуска не будет. Просмотреть unknown-резервы можно через `adc budget-reservations --status unknown`. После фактической проверки usage у провайдера оператор может выполнить `adc budget-reconcile <reservation_id> --actual-usd <cost> --by "operator" --reason "checked provider billing"`. Не используй `--actual-usd 0`, если реально не проверил отсутствие списания.
````
