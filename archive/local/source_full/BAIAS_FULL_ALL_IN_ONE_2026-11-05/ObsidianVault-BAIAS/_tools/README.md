# Vault tooling

Инструменты, которыми этот vault обновляется и читается агентом.

## Obsidian CLI
- `obsidian-tools/obsidian.mjs` — генератор заметок и статуса.
- `obsidian-tools/obsidian` — обёртка для PATH.

Установка на новой машине:
```bash
mkdir -p ~/.local/share/obsidian-tools ~/.local/bin
cp _tools/obsidian-tools/obsidian.mjs ~/.local/share/obsidian-tools/
cp _tools/obsidian-tools/obsidian ~/.local/bin/obsidian
chmod +x ~/.local/share/obsidian-tools/obsidian.mjs ~/.local/bin/obsidian
obsidian version
```

## Skills (для DSH)
- `skills/dev-team` — регламент многоагентной разработки.
- `skills/obsidian` — «подключись к обсидиан», статус, синхронизация, правки.

Установка:
```bash
mkdir -p ~/.dsh/skills
cp -r _tools/skills/dev-team ~/.dsh/skills/
cp -r _tools/skills/obsidian ~/.dsh/skills/
```

## Первичная настройка генератора
```bash
obsidian create --vault ~/ObsidianVault
obsidian project add PROJECT_NAME /path/to/project --description "…"
obsidian doctor
obsidian sync          # только если вы — публикатор vault
```

## Роли
- **Публикатор** (один на команду) запускает `obsidian sync`, обновляет `Files/`, `_Index`, `Structure`.
- Остальные читают, правят `Team/`, делают `obsidian git-sync`; `sync` не запускают.
