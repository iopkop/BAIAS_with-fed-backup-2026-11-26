---
project: "ADC-before-omniroute"
file: "docs/ARCHITECTURE.md"
lang: "markdown"
size: 9281
lines: 57
mtime: "2026-10-26T15:05:00.000Z"
sha256: 02df467c5a93ec09
tags:
  - project/ADC-before-omniroute
  - lang/markdown
generated: true
---
# docs/ARCHITECTURE.md

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `docs/ARCHITECTURE.md`

```markdown
# Архитектура AI Dev Company 0.4.2

## Цель и сохранённые роли

Архитектура не заменена B2B-агентом. Ядро — Python-оркестратор. AI CEO и другие роли вызывают модели через OpenRouter, а OpenCode — основной инструмент программирования. B2B workflow остаётся вспомогательным модулем-примером.

## Сквозной контур

1. **Инициализация**: пользователь передаёт готовое ТЗ через `--spec` либо обычное описание продукта через `--brief`/`--brief-file`. `CompanyService` создаёт отдельный workspace, Git repository и исходный checkpoint; исходный brief сохраняется в `input/brief.md`, а этот `input/` каталог игнорируется Git.
2. **AI CEO — спецификация**: если предоставлена только идея продукта, `AICEOPlanner.generate_specification` вызывает роль `ceo` в OpenRouter и формирует структурированный черновик технического задания, который сохраняется как `input/requirements.generated.md`. Результат проверяется на минимальную длину и структуру секций. При отказе/сбое исходный brief сохраняется и генерацию можно повторить командой `adc spec-generate`.
3. **AI CEO — план**: `AICEOPlanner` отправляет сохранённое ТЗ через роль `ceo` в OpenRouter. Ответ рассматривается как недоверенный JSON: ограничено число задач, длина полей, роли, уровни риска, критерии приёмки и зависимости. Зависимости могут ссылаться только на более ранние задачи, поэтому план — DAG без циклов.
4. **Сохранение плана**: `CompanyService.create_plan_from_ai` сохраняет задачи и зависимости без удаления истории. Задачи medium/high/critical получают собственный approval record.
5. **Оркестрация**: перед каждой задачей проверяются наличие задачи, завершённость зависимостей, локальный бюджет, workspace и task-specific approval. `run-ready` по умолчанию исполняет доступные задачи последовательно. `--parallel-workers N` запускает независимые ready-задачи в отдельных Git worktrees; commits сливаются детерминированно. При конфликте merge прерывается, рабочее дерево сохраняется для проверки человеком. `parallel-review` — отдельный режим обзоров через модель без редактирования файлов.
6. **OpenCode executor**: оркестратор поднимает временный host-side OpenRouter proxy, получает опубликованные цены выбранной модели и запускает один контейнер. Контейнер имеет read-only rootfs, `--network none`, ограничения CPU/RAM/PIDs, drop capabilities, `no-new-privileges`, UID/GID текущего пользователя, `/tmp` tmpfs и только RW mount соответствующего проекта. Нет Docker socket, host home или произвольного egress.
7. **Доступ к LLM из контейнера**: OpenCode обращается к loopback TCP bridge, который через временный Unix socket пересылает HTTP к host proxy. Ключ OpenRouter остаётся только в оркестраторе. Proxy сверяет временный Bearer token, пути `/api/v1/models` и `/api/v1/chat/completions`, единственный model ID, явную поддержку `tools` по текущему каталогу, размер запроса, max tokens и бюджет одного запуска. Proxy завершает работу после coding task.
8. **Финализация**: результат/ошибки и usage/cost записываются в SQLite; успешные изменения checkpoint'ятся Git. Неизвестная стоимость не обозначается как точная и оставляет резерв в неопределённом состоянии. После failure downstream задачи остаются заблокированными зависимостями. Для `failed`/`merge_conflict` есть `adc task-resolve`, который лишь фиксирует ручную аттестацию оператора после проверки чистого основного checkout; он не запускает автоматические тесты.
9. **Обслуживание**: CLI даёт status/approvals/audit/budget; backup/restore проверяет целостность SQLite.

## Компоненты

| Файл | Назначение |
|---|---|
| `cli.py`, `config.py` | CLI, `.env`, doctor/setup, процесс `develop` |
| `ai_planner.py` | AI CEO, JSON plan validation, risk escalation, dependency DAG |
| `service.py`, `planner.py`, `specs.py` | Workspace, offline fallback planner, import/extraction of spec |
| `orchestrator.py`, `agents.py` | Task lifecycle, approvals, roles, ready queue, audit, review pool |
| `router.py` | OpenRouter routes/fallback, catalog/pricing, budget settlement |
| `opencode.py` | Docker container launch / explicit less-safe host mode |
| `openrouter_proxy.py` | Short-lived model-limited proxy, usage extraction and cost guard |
| `scripts/opencode_proxy_bridge.py` | Local loopback bridge inside `--network none` container; carries HTTP through Unix socket only |
| `git_workspace.py` | `.gitignore`, initial Git, task checkpoints |
| `budget.py`, `approvals.py`, `db.py` | Budget / approvals / SQLite and migrations |
| `backup.py` | Backup and restore with integrity checks |
| `leads.py` | Optional CSV-based B2B workflow, not the core company runtime |

## Текущий исполнитель и совместимость (26 октября 2026 года)

`Dockerfile.executor` закрепляет OpenCode 1.x на `opencode-ai@1.19.4` (публичный npm latest и changelog v1.19.4 от 22 октября 2026 года). Версия выбрана намеренно, чтобы работать с документированным v1 `opencode run`; OpenCode 2 использует отдельный major release и не считается автоматически взаимозаменяемым. В среде этой проверки нет Docker daemon и бинарника OpenCode, поэтому runtime-совместимость кода адаптера с установленным бинарником остаётся непроверенной.

## Runtime/compatibility references

- OpenCode CLI documents `opencode run`, `--model`, `--agent`, and `--dir`: <https://docs.opencode.ai/docs/cli/>
- OpenCode providers support custom `baseURL`: <https://docs.opencode.ai/docs/providers/>
- OpenCode permissions use `allow`, `ask`, `deny`, including wildcard bash patterns: <https://docs.opencode.ai/docs/permissions/>
- OpenRouter model catalog/prices: <https://openrouter.ai/docs/api/api-reference/models/get-models>
- OpenRouter Chat Completions: <https://openrouter.ai/docs/api/api-reference/chat/send-chat-completion-request>

These references support interface selection only. Real Docker image creation, `opencode run`, and live API calls were not possible in the preparation environment.

## Deliberate limits

- Параллельное редактирование доступно через Git worktrees только для задач, зависимости которых уже завершены. Нет автоматического разрешения конфликтов. После ручного слияния оператор должен проверить код/критерии и явно записать результат через `adc task-resolve`.
- Executor has no external network. Dependency downloads/package installation requiring internet are currently unsupported inside coding tasks. Prepare dependencies in a controlled build image or add a separately reviewed egress mechanism.
- SQLite remains local single-instance storage; no PostgreSQL, durable queue, web UI, identity/RBAC or multi-node execution is implemented.
- No automatic deployment, destructive production operation, outbound message sender or production credential mounting.
- AI CEO generates a proposed plan; it does not have unlimited authority to rewrite budget/permissions or bypass approvals.
```
