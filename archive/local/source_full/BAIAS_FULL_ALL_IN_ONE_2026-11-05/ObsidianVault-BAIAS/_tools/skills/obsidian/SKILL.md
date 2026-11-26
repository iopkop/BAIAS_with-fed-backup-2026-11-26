---
name: obsidian
description: "Работа с командным Obsidian-vault: подключиться, посмотреть проекты и этап работы, обновить vault из файлов проектов, записать прогресс/задачи/решения в Team-заметки, синхронизировать через git. Использовать по фразам «подключись к обсидиан», «что в vault», «на каком мы этапе», «обнови обсидиан», «создай хранилище»."
whenToUse: "Пользователь просит посмотреть или обновить Obsidian, узнать статус проекта в vault, записать прогресс/решения/задачи, создать новый vault либо синхронизировать его с командой."
user-invocable: true
---

# Obsidian vault: подключение, чтение, запись

## Расположение
- Vault по умолчанию: `~/ObsidianVault`; точный путь: `obsidian path`.
- Конфиг: `~/.config/obsidian-tools/config.json` (vault, проекты, исключения).
- CLI: `obsidian` (в `~/.local/bin`), всегда можно вызывать с `--json`.
- Приложение: запускается из меню GNOME («Obsidian») или командой `obsidian open`.

## «Подключись и скажи, на каком мы этапе»
1. `obsidian status --json` — vault, проекты, число файлов, время последней синхронизации, git-ветка/изменения.
2. Прочитай `Home.md`, затем `Projects/<name>/_Index.md`.
3. Прочитай `Projects/<name>/Team/Status.md`, `Tasks.md`, `Decisions.md` — это источник правды о ходе работ.
4. Если файлы проекта новее последней синхронизации (status покажет `syncedAt`), сначала выполни `obsidian sync`, затем читай.
5. Ответь коротко: этап, что сделано, что дальше, риски/блокеры, незакоммиченные изменения.

## Обновить vault из кода
- `obsidian sync` — инкрементально (пишет только изменённые файлы, удаляет заметки удалённых файлов).
- `obsidian sync --force` — перезаписать всё (после смены шаблонов/рендера).
- `obsidian sync --project NAME` — только один проект.
- После sync при наличии git-remote: `obsidian git-sync` (pull --rebase, commit, push).

## Вносить изменения (агент — сам)
- Правь только `Projects/<name>/Team/*.md` (Status/Tasks/Decisions) — это НЕ генерируемые файлы.
- Заметки с `generated: true` (Files/, _Index.md, Structure.md, Home.md) перезаписываются при sync — не редактируй их вручную.
- Запись в vault лежит ВНЕ рабочей папки сессии: используй write/edit с подтверждением `danger-full-access` (обоснование: «запись в Obsidian vault по просьбе пользователя») либо `bash` с тем же разрешением.
- После правок Team-заметок: `obsidian git-sync`, если remote настроен.
- Не сохраняй секреты (`.env`, ключи, токены); генератор их и так исключает.

## Создать новый vault
```sh
obsidian create --vault ~/VaultName
obsidian project add PROJECT_NAME /path/to/project --description "…"
obsidian sync
```
Старый vault при этом не удаляется; конфиг переключается на новый (`obsidian path`).

## Облако и команда
- Vault — git-репозиторий. Для команды: `git remote add origin <URL>` + `git push -u origin master` (или main), коллеги клонируют и открывают в Obsidian.
- Обновления: `obsidian sync` → `obsidian git-sync`; перед правками делай `git pull --rebase`.
- Альтернатива — Obsidian Sync (встроенный, платный): просто открыть ту же папку vault и включить Sync в приложении.
- Конфликты git не разрешай автоматически: покажи пользователю файлы и предложи вариант.

## Быстрые проверки
- `obsidian doctor` — vault/git/приложение/проекты.
- `obsidian project list` — какие проекты синхронизируются.
