---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docs/SECURITY.md"
lang: "markdown"
size: 911
lines: 10
mtime: "2026-10-26T10:24:48.000Z"
sha256: 9c139ada75b5744e
tags:
  - project/ADC-current
  - lang/markdown
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docs/SECURITY.md

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docs/SECURITY.md`

```markdown
# Политика безопасности

- Не запускать от root.
- OpenCode выключен по умолчанию.
- Проекты изолируются по рабочим каталогам.
- Запрещены shell=True и произвольные shell-операторы.
- Production-деплой, внешняя публикация и запись в production-БД требуют отдельного подтверждения и не реализованы автоматически.
- Секреты не хранятся в Git и не передаются в промпт без необходимости.
- Перед production добавить OS/container sandbox, ограничения ресурсов и сети, аутентификацию решений согласования, секрет-хранилище, резервные копии и аудит.
```
