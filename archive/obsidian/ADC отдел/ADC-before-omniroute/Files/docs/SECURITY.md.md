---
project: "ADC-before-omniroute"
file: "docs/SECURITY.md"
lang: "markdown"
size: 9738
lines: 40
mtime: "2026-10-26T15:05:00.000Z"
sha256: bdd6abded6bd9ebc
tags:
  - project/ADC-before-omniroute
  - lang/markdown
generated: true
---
# docs/SECURITY.md

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `docs/SECURITY.md`

```markdown
# Политика безопасности AI Dev Company 0.4.2

## Реализованные барьеры

- OpenRouter/OpenCode отключены по умолчанию; рабочий сценарий настройки включает их через интерактивный `adc setup`.
- Оркестратор отказывается запускать coding executor от `root`; использует список аргументов `subprocess.run(..., shell=False)` и проверяет, что workspace находится внутри разрешённого корня.
- Любая задача проходит проверки зависимостей, статуса, task-specific approvals и локального бюджета. Задачи medium/high/critical не исполняются без подтверждения человека, даже при `--yes`.
- AI CEO output проверяется как JSON с ограниченной схемой. Зависимости могут ссылаться только на более ранние задачи. Риск внешнего/production/destructive действия повышается до `critical` по известным шаблонам; модель не является источником полномочий.
- Docker executor использует `--network none`, read-only root filesystem, drop capabilities, no-new-privileges, ограничение CPU/RAM/PIDs, непривилегированный UID/GID, tmpfs `/tmp` и ровно один RW mount — workspace текущего проекта. Docker socket и домашний каталог хоста внутрь контейнера не монтируются.
- OpenRouter API key не передаётся в container environment/config. Внутри `OPENCODE_CONFIG_CONTENT` находится только случайный task-scoped proxy token; ключ используется proxy на стороне оркестратора. Proxy доступен контейнеру через локальный bridge + временный Unix socket, валидирует bearer token, разрешает только модели и маршруты OpenRouter, требует явной поддержки `tools` у coding model, ограничивает output tokens/body size и предоценивает сумму запроса.
- Временный Unix-socket каталог доступен только владельцу; socket доступен владельцу. После окончания задания proxy закрывается, каталог удаляется.
- `adc setup` скрывает ввод ключа и устанавливает `0600` на `.env`. Ключ не печатается/не помещается в аргументы CLI.
- Бюджет резервируется перед вызовом. Usage/cost классифицируется по источнику; если ответ provider не позволяет определить расход, резерв остаётся в неопределённом состоянии вместо ложного сообщения о точной сумме.
- Каждое успешное действие исполнения checkpoint'ится в Git. `.gitignore` исключает common credentials (`.env`, `.env.*` кроме `.env.example`, private keys, secrets/) и локальные runtime directories.
- Параллельные задачи запускаются в отдельных Git worktrees. Слияние выполняется последовательно; conflict останавливает обработку, сохраняет worktree и создаёт audit event. Нет автоматической стратегии «ours/theirs» или автоматического merge resolution.
- `adc task-resolve` требует автора/причину и чистый основной checkout и пишет событие `task_human_resolved`; это запись ручной аттестации, а не автоматическая проверка содержимого.
- Операции и ошибки журналируются. CSV export защищает от formula injection. B2B черновики требуют одобрения человеком; sender отсутствует.

## Существенные остаточные риски

1. **Docker daemon — граница доверия.** Любой пользователь, имеющий доступ к Docker daemon, часто фактически обладает широкими привилегиями на хосте. Используйте выделенный сервер/VM и обычную учётную запись; не публикуйте доступ к Docker daemon.
2. **Не полноценная VM/sandbox ядра.** Docker isolation сокращает доступ, но не заменяет отдельную VM/host для недоверенного кода. Нет собственного seccomp/AppArmor-профиля и user namespace configuration в поставке; используйте защиту Docker/ОС по вашей политике.
3. **Изоляция сети блокирует загрузки.** `--network none` не позволяет coding agent скачивать зависимости. Это намеренная защита от произвольного egress; новые зависимости должны предварительно готовиться в одобренном build-окружении. Нельзя отключать network isolation для удобства без отдельной модели угроз/согласования.
4. **Планировщик может ошибаться.** LLM может сформировать неполный, неверный или вредоносно интерпретированный план. Валидация структуры не гарантирует корректности замысла. Просматривайте план до критичных действий, особенно если в ТЗ есть внешние системы.
5. **Approval не равно безопасная операция сама по себе.** Приложение сохраняет решения, но не реализует отдельный sandbox для каждой системной команды и не имеет production deployment workflow; не подключайте production credentials.
6. **Бюджет — не billing authority.** Оценка цены и токенов приближённая. Реальная стоимость может превысить предоценку. Ограничения расходов нужно включать на стороне OpenRouter.
7. **Пакет OpenCode закреплён, но весь build не воспроизводим побайтно.** `Dockerfile.executor` фиксирует `opencode-ai@1.19.4` на 26 октября 2026 года, но `node:22-bookworm-slim` и apt-пакеты не закреплены digest/полными версиями. Для production фиксируйте digest базового образа и обновляйте зависимости через review, rebuild и integration tests.
8. **Host mode менее безопасен.** `ADC_OPENCODE_MODE=host` оставлен для явного legacy/debug использования, но не изолирует код на уровне Docker. Не используйте для недоверенного проекта.
9. **Нет production identity/ops слоя.** Не реализованы user authentication/RBAC, secrets manager, PostgreSQL HA, durable queue, monitoring/alerting, automated retention policy or deployment approvals. Система не подходит для многопользовательской production эксплуатации.
10. **B2B module limitations.** Data comes only from CSV; URLs and facts aren't remotely verified. Do not bypass CAPTCHA/access controls or automate unsolicited messages. Human must review sources, contact basis, exclusions and all outbound content.

## Обязательные правила эксплуатации

- Никогда не передавайте реальные production credentials проектному агенту.
- Не кладите API keys в ТЗ, workspace, исходники, test fixtures, Git, issue text или logs.
- Используйте только разрешённые API и sources; не обходите CAPTCHA, paywalls или anti-bot restrictions.
- Не разрешайте deployment, payments, external messages, destructive data operations, permission changes и production writes без отдельного review/approval и специализированного процесса выполнения.
- Проверяйте фактический `adc doctor`, Docker image build и первый OpenCode task на disposable test project до использования. Для `merge_conflict` сначала изучите сохранённый worktree/diff и выполните необходимые тесты; не отмечайте задачу завершённой только для снятия блокировки.
- Настройте server-level backups и OpenRouter spending limits; локальные SQLite копии не заменяют инфраструктурное резервирование.
```
