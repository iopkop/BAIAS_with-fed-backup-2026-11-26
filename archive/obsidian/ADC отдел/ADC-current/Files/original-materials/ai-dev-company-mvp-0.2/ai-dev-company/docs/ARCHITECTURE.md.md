---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docs/ARCHITECTURE.md"
lang: "markdown"
size: 910
lines: 8
mtime: "2026-10-26T10:24:48.000Z"
sha256: 096d0d3e6eb628cf
tags:
  - project/ADC-current
  - lang/markdown
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docs/ARCHITECTURE.md

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docs/ARCHITECTURE.md`

```markdown
# Архитектура MVP

Поток: регистрация проекта → создание плана → запросы согласования для задач среднего риска → будущий исполнитель → тестирование и аудит.

Компоненты: CLI, CompanyService, Planner, Approval Manager, Budget Controller, SQLite и opt-in OpenCode Adapter.

Ограничения: CEO/LLM и Model Router ещё не подключены; PDF/DOCX не парсятся; расходы не синхронизированы с провайдером; approval registry не является системной песочницей. Перед production требуются PostgreSQL, аутентификация, миграции, контейнерная изоляция исполнителей и end-to-end проверка разрешений.
```
