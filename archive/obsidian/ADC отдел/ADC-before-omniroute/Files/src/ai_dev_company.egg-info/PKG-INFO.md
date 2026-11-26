---
project: "ADC-before-omniroute"
file: "src/ai_dev_company.egg-info/PKG-INFO"
lang: "text"
size: 21535
lines: 168
mtime: "2026-10-29T20:47:19.000Z"
sha256: a1a55d035dea6d22
tags:
  - project/ADC-before-omniroute
  - lang/text
generated: true
---
# src/ai_dev_company.egg-info/PKG-INFO

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company.egg-info/PKG-INFO`

````text
Metadata-Version: 2.4
Name: ai-dev-company
Version: 0.5.0
Summary: Safety-first AI development orchestrator
Requires-Python: >=3.11
Description-Content-Type: text/markdown
Provides-Extra: dev
Requires-Dist: pytest>=8.0; extra == "dev"
Provides-Extra: pdf
Requires-Dist: pypdf<7,>=5.0; extra == "pdf"
Provides-Extra: gui
Requires-Dist: fastapi<1,>=0.115; extra == "gui"
Requires-Dist: uvicorn<1,>=0.30; extra == "gui"
Requires-Dist: python-multipart<1,>=0.0.9; extra == "gui"
Requires-Dist: pypdf<7,>=5.0; extra == "gui"
Provides-Extra: all
Requires-Dist: pytest>=8.0; extra == "all"
Requires-Dist: fastapi<1,>=0.115; extra == "all"
Requires-Dist: uvicorn<1,>=0.30; extra == "all"
Requires-Dist: python-multipart<1,>=0.0.9; extra == "all"
Requires-Dist: pypdf<7,>=5.0; extra == "all"

# AI Dev Company — 0.5.0

## Веб-интерфейс ADC (GUI)

Для русскоязычной панели управления проектами запустите `adc gui` или `adc-gui` после установки `python -m pip install -e '.[gui]'`. По умолчанию интерфейс доступен только локально: <http://127.0.0.1:8765>. GUI интегрирован с существующими сервисами ADC и не создаёт отдельный планировщик задач. Инструкции по PDF, настройкам, сетевой безопасности, остановке и ограничениям находятся в [docs/GUI_RU.md](docs/GUI_RU.md); Linux install — в [docs/INSTALL_LINUX_RU.md](docs/INSTALL_LINUX_RU.md).


**Основной продукт этого репозитория — AI Dev Company, а не B2B-агент.** Сохраняется исходная архитектура: Python-оркестратор руководит проектами и задачами, AI CEO через OpenRouter анализирует ТЗ и составляет план, а OpenCode выполняет задачи программирования в отдельном Docker-контейнере. B2B workflow остаётся только примером/дополнительным модулем, который впоследствии может быть создан и обслуживаться самой AI Dev Company.

Это локальная бета-версия с автоматизированным контуром планирования/исполнения. Unit-тесты и mocked end-to-end тесты проходят, но фактическая сборка Docker executor, реальный запуск OpenCode и живые запросы к OpenRouter должны быть проверены на целевой машине — в среде подготовки отсутствовали Docker, OpenCode и рабочий API key. Поэтому проект ещё нельзя считать production-ready или полностью проверенным в реальной среде.

## Что делает AI Dev Company 0.5.0

- Сохраняет ТЗ проекта в отдельном workspace; для каждого нового проекта создаёт Git-репозиторий и начальный checkpoint.
- AI CEO отправляет ТЗ в выбранную модель OpenRouter, просит составить индивидуальный план из задач, ролей, критериев приёмки, оценок риска и зависимостей; план проверяется по схеме перед сохранением.
- Реестр ролей поддерживает встроенные и динамические роли. Незнакомая роль по умолчанию получает ограниченные права, а не новые полномочия.
- Оркестратор проверяет зависимости, разрешения и бюджет до передачи задачи OpenCode. По умолчанию разработка идёт последовательно. При `--parallel-workers N` независимые ready-задачи получают отдельные Git worktrees; успешные commit-ы сливаются по очереди. Конфликты не разрешаются автоматически.
- OpenCode запускается через `opencode run` внутри отдельного Docker-контейнера: root filesystem read-only, ограничение CPU/RAM/PIDs, непривилегированный UID/GID, единственный RW-mount проекта, без Docker socket и без сетевого интерфейса.
- Реальный OpenRouter key остаётся в процессе оркестратора. Задача OpenCode получает временный токен только для одной модели; запросы проходят через host-side proxy с проверкой маршрута, оценкой расходов, лимитом выходных токенов и учётом provider usage. Контейнер соединяется с proxy через временный Unix socket и loopback bridge.
- До запуска задачи резервируется сумма из локального бюджета. Расход помечается как сообщённый провайдером, оценённый по токенам или неизвестный; неизвестный результат не маскируется под точное списание.
- Задачи medium/high/critical требуют индивидуального одобрения человека. Команда `--yes` не обходит этот барьер.
- После успешного выполнения создаётся Git checkpoint. Журнал сохраняет задачи, решения, ошибки, расходы, модели, продолжительность и контрольные точки.
- Есть SQLite, миграции начальной схемы, backup/restore с проверкой целостности, CLI, тесты, Dockerfile/Compose и инструкции Linux.

## Быстрый запуск на Linux

Требуется Debian/Ubuntu-подобная система, Python 3.11+, Git, Docker Engine + Docker Compose plugin и обычный непривилегированный пользователь, которому разрешено вызывать Docker. Не запускайте оркестратор от root.

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip git
# Установите Docker Engine/Compose plugin способом, рекомендуемым для вашего дистрибутива.
cd ai-dev-company
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e '.[all]'
cp .env.example .env
chmod 600 .env
pytest -q
```

Настройте OpenRouter и соберите executor:

```bash
adc setup
adc doctor
```

`adc setup` просит ключ скрытым вводом, проверяет авторизованный каталог моделей OpenRouter и предлагает только модели с опубликованной ценой и явной поддержкой `tools` — OpenCode использует tool-calling для редактирования файлов и выполнения разрешённых команд. Настройки записываются в `.env` с правами `0600`. По умолчанию команда пытается собрать `ai-dev-company-opencode:latest`. Ключ не печатается и не передаётся OpenCode напрямую. При отсутствии Docker сборка не завершится; после установки Docker повторите `adc executor-build`.

Задайте бюджет и описание задачи. В `.env` по умолчанию месячный лимит — `$100`, дневной — `$5`, резерв на задачу OpenCode — `$0.50`. Это локальные предохранители, а не замена ограничениям расходов в аккаунте OpenRouter. `adc develop` до платных вызовов CEO выводит предупреждение; router резервирует оценочную стоимость вызова по опубликованным ценам перед отправкой запроса.

```bash
cat > requirements.md <<'EOF'
Создай небольшое приложение для ...
Функциональные требования:
1. ...
2. ...
Критерии приёмки:
- ...
Ограничения, стек, тесты и порядок запуска:
- ...
EOF

adc develop --name my-first-project --spec ./requirements.md
```

Если у тебя пока нет готового ТЗ, можно начать с бизнес-идеи обычным текстом. AI CEO сначала создаст проверяемый черновик спецификации, сохранит его, затем сформирует план:

```bash
adc develop --name my-first-project --brief "Создай локальный HTTP API для заметок с SQLite, тестами и инструкцией запуска"
# Для многострочной идеи:
adc develop --name my-first-project --brief-file ./product-idea.md
```

Рекомендую сначала запускать без `--yes`: посмотри файл `workspace/<project-id>/input/requirements.generated.md` и план. Если генерация прервалась, brief останется в `input/brief.md`, и её можно повторить командой `adc spec-generate <project_id>`.

Команда возвращает ID проекта, AI CEO строит план, и оркестратор начинает выполнять доступные low-risk задачи. Задачи со средним/высоким/критическим риском и задачи, зависящие от них, будут ждать одобрения. Если запускать сначала только планирование, уберите `--yes`; затем проверьте `adc status <project_id>` и `adc approvals <project_id>`.

Первый практический проект из исходного архива — B2B-агент. Его исходное PDF-ТЗ сохранено в `original-materials/tehnicheskoe_zadanie_ii_agenta_poisku_klientov.pdf`. Когда AI Dev Company сама будет настроена и проверена, передай это ТЗ её AI CEO (без `--yes`, чтобы сначала просмотреть план):

```bash
adc develop --name b2b-client-finder --spec ./original-materials/tehnicheskoe_zadanie_ii_agenta_poisku_klientov.pdf
```

Это поручение на разработку будущего проекта; наличие PDF и вспомогательного B2B-модуля в репозитории не означает, что такой продукт уже реализован.

Чтобы одобрить конкретную задачу, используйте ID одобрения, а не ID задачи:

```bash
adc approvals <project_id>
adc approve <project_id> <approval_id> --by "operator"
adc run-ready <project_id> --yes --max-tasks 8 --reserve-usd 0.50 --max-retries 1
# Опционально: до 2 независимых задач параллельно; используйте после чтения раздела безопасности
adc run-ready <project_id> --yes --max-tasks 8 --reserve-usd 0.50 --parallel-workers 2 --max-retries 1
adc status <project_id>
adc audit <project_id>
adc budget
adc budget-reservations --status unknown
# После проверки биллинга можно снять unknown-резерв только с явной аттестацией человека:
adc budget-reconcile <reservation_id> --actual-usd 0.012 --by "operator" --reason "verified against OpenRouter usage"
# После аварийного завершения: сначала останови все процессы ADC для этого проекта:
adc recover <project_id> --older-than-minutes 60 --by "operator" --confirm
```

Полная инструкция: [`docs/INSTALL_LINUX_RU.md`](docs/INSTALL_LINUX_RU.md). Резервное копирование: [`docs/BACKUP_RESTORE_RU.md`](docs/BACKUP_RESTORE_RU.md).

## Поведение бюджетов и API

- AI CEO и роль-ориентированный Router используют `ADC_MODEL_ROUTES_JSON` и OpenRouter catalog `/api/v1/models`.
- Для выполнения задач OpenCode необходим `ADC_OPENCODE_MODEL=openrouter/<provider/model>` и Docker-mode. `adc setup` настраивает единую выбранную модель для ролей по умолчанию, исключая chat-only модели без заявленной поддержки `tools`; маршруты можно отредактировать после установки. `adc doctor` и task proxy также проверяют tool-calling для coding model.
- Лимит `--reserve-usd` действует как верхний предел предоценки одного запуска через proxy. Стоимость модели может отличаться от предоценки провайдера; реальная стоимость берётся из ответа usage, когда предоставлена. Если usage неизвестен, резерв удерживается консервативно.
- Включите лимиты расходов и уведомления у самого OpenRouter. Локальная база не может управлять лимитами аккаунта провайдера.
- `adc doctor` проверяет локальную готовность. Без `--no-network` он может выполнить текущий запрос к каталогу моделей; запросы не запускаются скрытно во время установки пакета.

## Первый безопасный smoke-проект

После того как `adc doctor` показывает `ready: true`, используй `examples/first_live_project_spec.md`. Это маленький local-only JSON API на Python + SQLite без внешних зависимостей. Сначала запусти без `--yes`, проверь план и риски; затем исполняй low-risk задачи с `--yes` и вручную одобряй необходимые medium/high/critical задачи. Это подготовленное ТЗ для первого живого испытания, **а не заявление, что ADC уже создал приложение через реальный OpenCode**.

Для повторных попыток кодирования доступен `--max-retries 0..3` (по умолчанию 1, то есть максимум две попытки на задачу). Автоповтор не применяется, если кодер завершился с нулевым кодом, но checkpoint не удался, если произошёл timeout-исключение или если стоимость обращения к провайдеру неизвестна.

После аварийного завершения `adc recover` требует `--confirm`, личности оператора и минимального возраста 5 минут (по умолчанию 60). Выполняй его только когда все ADC-процессы этого проекта остановлены. Команда переводит stale `running` задачи в `failed`, а оставшиеся pending-резервы — в `unknown`, но не повторяет задачи автоматически. Просмотр и ручная сверка unknown-резерва: `adc budget-reservations --status unknown` и `adc budget-reconcile ...`; используй последнее только после проверки биллинга провайдера.

## Ограничения изоляции и разработки

Кодер-контейнер запускается с `--network none`. Это закрывает произвольный исходящий доступ и не позволяет агенту напрямую обращаться к интернету или отправлять исходники на произвольные сайты; доступ к модели идёт через узкий временный proxy. **Это также означает, что OpenCode внутри задачи не сможет сам скачать новые npm/pip/apt зависимости.** Установку новых зависимостей нужно заранее обеспечить в утверждённом окружении/образе либо делать отдельным проверяемым процессом. Не включайте произвольный сетевой доступ, чтобы «обойти» ограничение.

В текущей версии ещё не реализованы PostgreSQL, веб-панель, аутентификация и RBAC пользователей, фоновые worker-очереди, автоматическое исправление ошибок по неограниченному циклу, полноценный релиз и длительное обслуживание production-проектов. Восстановление после crash пока запускается явно оператором через `adc recover`, а не автоматическим фоновым supervisor. Параллельные задачи поддерживаются через отдельные Git worktrees, но конфликт требует ручного разрешения. Выполнение пошаговое; после успешной задачи создаётся Git checkpoint, а плановые решения и опасные действия должны проверяться человеком.

Образ executor закреплён на `opencode-ai@1.19.4` (npm latest, проверено 26 октября 2026 года). Версию следует обновлять явно: просмотр release notes, rebuild, smoke tests и проверка совместимости config/permissions. В текущей среде Docker build/OpenCode/реальный OpenRouter не запускались — см. [фактический отчёт](docs/STATUS_REPORT_RU.md).

## Дополнительный B2B workflow

В репозитории сохранён вспомогательный модуль B2B-лидов: CSV-импорт, дедупликация и объяснимый ICP-score, provenance источников, черновики сообщений и ручное одобрение. Он не является ядром AI Dev Company и не выполняет автоматическое интернет-исследование или отправку сообщений. Примеры компаний синтетические, а домены `.invalid` намеренно недействительны. См. [`docs/B2B_AGENT_RU.md`](docs/B2B_AGENT_RU.md).

## Автоматические проверки и совместимость

- CLI/внутренние сервисы: `pytest -q` и `python scripts/smoke_cli.py`.
- AI CEO → зависимости → executor → Git checkpoint, плюс параллельный worktree-run: `pytest -q tests/test_company_loop.py` использует fake router/executor и не создаёт видимость живого API-вызова.
- Ручное разрешение failed/merge-conflict задачи с audit: `adc task-resolve <project_id> <task_id> --by "operator" --reason "Reviewed and merged changes"`; команда только фиксирует человеческое решение и требует чистый основной checkout.
- Proxy-проверки: unit-тесты имитируют ответы OpenRouter и проверяют ограничение модели, auth-токен и Unix-socket bridge.
- Реальная совместимость CLI OpenCode опирается на документированные `opencode run`, `--model`, `--agent`, `--dir`: <https://docs.opencode.ai/docs/cli/>.
- OpenCode provider docs подтверждают custom `baseURL`: <https://docs.opencode.ai/docs/providers/>; permissions и wildcard-правила: <https://docs.opencode.ai/docs/permissions/>.
- Тестовый отчёт фиксирует только фактически выполненные проверки: `test-results/test-run-20261026.txt`, `test-results/company-loop-smoke-20261026.txt`, `test-results/smoke-run-20261026.txt`.
````
