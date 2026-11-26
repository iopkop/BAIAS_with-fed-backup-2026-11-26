---
project: "ADC-before-omniroute"
file: "docs/BACKUP_RESTORE_RU.md"
lang: "markdown"
size: 3475
lines: 44
mtime: "2026-10-26T10:13:12.000Z"
sha256: 58ea1a0e945d0adf
tags:
  - project/ADC-before-omniroute
  - lang/markdown
generated: true
---
# docs/BACKUP_RESTORE_RU.md

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `docs/BACKUP_RESTORE_RU.md`

````markdown
# Резервное копирование и восстановление

В текущем MVP используется SQLite. Команды ниже не заменяют off-host backup: храните копию отдельно от сервера, ограничьте доступ и периодически проверяйте восстановление. Для production нужны политика хранения, шифрование/защищённое хранилище и автоматизированные restore-drills.

## Создать резервную копию

Из корня проекта, с активированным виртуальным окружением:

```bash
mkdir -p backups
adc backup --output ./backups/adc-manual.sqlite3
```

Команда использует SQLite online backup API и выполняет `PRAGMA integrity_check`. Если указанный файл уже существует, команда не перезаписывает его. Для повторной копии используйте новое имя. По умолчанию `adc backup` выбирает имя со временем UTC внутри каталога `backups/`.

## Проверить копию без восстановления

```bash
python - <<'PY'
import sqlite3
p = "./backups/adc-manual.sqlite3"
with sqlite3.connect(p) as con:
    print(con.execute("PRAGMA integrity_check").fetchone()[0])
    print("projects:", con.execute("SELECT count(*) FROM projects").fetchone()[0])
PY
```

Ожидаемый результат `integrity_check`: `ok`. Убедитесь, что резервная копия содержит ожидаемые проекты.

## Восстановить

**Восстановление перезаписывает действующую базу по пути `ADC_DATA_DIR/adc.sqlite3`.** Сначала остановите процессы, которые используют эту базу, и сделайте отдельную копию текущего файла.

```bash
adc backup --output ./backups/pre-restore.sqlite3
adc restore --backup ./backups/adc-manual.sqlite3 --confirm
```

Флаг `--confirm` обязателен при восстановлении поверх уже существующей базы. Команда проверяет целостность резервной копии, наличие таблицы `projects` и целостность результата восстановления. После восстановления выполните `adc status <project_id>`, `adc report <project_id>` и `pytest -q`.

## Периодический план

Для бета-версии назначьте системный cron/systemd timer на тихое время, используйте уникальное имя резервной копии, ограничьте права каталога (`chmod 700 backups`) и настройте удаление старых копий согласно реальному сроку хранения. Периодически восстанавливайте копию в отдельную тестовую директорию. Автоматическое расписание и ротация в проекте пока не реализованы; не следует считать наличия CLI-команды готовой политикой DR.
````
