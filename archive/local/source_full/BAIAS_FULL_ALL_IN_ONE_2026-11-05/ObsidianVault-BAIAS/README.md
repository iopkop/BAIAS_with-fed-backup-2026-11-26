# Obsidian vault: проекты команды

Этот vault генерируется утилитой `obsidian` из локальных проектов.

- `Home.md` — обзор
- `Projects/<name>/_Index.md` — обзор проекта
- `Projects/<name>/Structure.md` — структура
- `Projects/<name>/Team/` — статус, задачи, решения (правится вручную)
- `_meta/sync-state.json` — состояние синхронизации

## Команды
```sh
obsidian sync            # обновить заметки из проектов
obsidian status --json   # состояние vault и проектов
obsidian project add NAME /path/to/project
obsidian git-sync        # закоммитить и запушить (если есть remote)
```

## Облако / команда
1. `git init` уже выполнен; добавьте remote: `git remote add origin <URL>`
2. `git push -u origin main`
3. Коллеги клонируют vault и открывают его в Obsidian.

## Автосинк (Obsidian Git)
В vault установлен плагин **Git** (2.42.0): авто-commit и push каждые 10 минут, pull при старте.
- Плагин работает только при открытом Obsidian.
- На каждом устройстве: Settings → Community plugins → включить **Git** (файлы плагина уже в репозитории).
- Настройки плагина (`data.json`) не коммитятся — у каждого свои.
- Ручной запуск: командная палитра → `Git: Commit-and-sync`.
- SSH-ключ этого устройства добавлен в GitHub; для другого устройства нужен свой ключ или HTTPS-токен.
