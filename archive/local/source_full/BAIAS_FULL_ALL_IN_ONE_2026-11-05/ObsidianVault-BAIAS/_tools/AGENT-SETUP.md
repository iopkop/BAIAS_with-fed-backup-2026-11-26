# Промт для агента коллеги (DSH + Obsidian)

Скопируй текст ниже в чат своему агенту DeepSeek Harness.

---

Ты — агент DeepSeek Harness (DSH) на машине коллеги. Настрой такой же рабочий стек, как у владельца проекта, и подключи к общему Obsidian-vault в GitHub. Действуй по шагам, проверяй результат, перед перезапусками и деструктивными действиями спрашивай подтверждение.

0. Вводные (спроси, если неизвестно)
- URL приватного git-репозитория vault (например `git@github.com:OWNER/BAIC.git`).
- Пути к локальным проектам, которые нужно отражать в vault.
- Имя профиля DSH (обычно `web`).
- Роль машины: «публикатор» (генерирует заметки из кода) или «читатель» (только читает и правит Team-заметки).
Проверь: `dsh --version` (ориентир 0.2.1-rc.5), `node -v` (>=22.19), `git --version`, `pnpm -v` (если нет — `npm i -g pnpm`).
Сделай бэкап профиля: `cp -a ~/.dsh/profiles/<profile> ~/.dsh/profiles/<profile>.bak-$(date +%Y%m%d-%H%M)`.

1. Плагины DSH (точные версии; сверь совместимость с текущим dsh)
```bash
dsh plugin --profile <profile> add --save-exact @nanmicoder/dsh-agent-teams@0.1.28
dsh plugin --profile <profile> add dsh-better-sidebar@0.28.2
dsh plugin --profile <profile> add dsh-context
```
Проверь, что все три попали в `~/.dsh/profiles/<profile>/package.json` → `dsh.profile.bundles`.
Если версия DSH другая — сверь `engines.dsh`/`peerDependencies` (`pnpm view <pkg> engines peerDependencies`) и подбери совместимые версии; не игнорируй диапазоны.

2. Включи официальный worktree-бандл: добавь `"@deepseek-ai/dsh-experimental-tool-worktree"` в `dsh.profile.bundles` (после agent-team-profile).

3. Настрой AgentTeams — добавь в `~/.dsh/profiles/<profile>/cordis.patch.yml`:
```yaml
- id: agent-teams
  name: "@nanmicoder/dsh-agent-teams"
  config:
    stateDir: .agent-teams
    memberProvider: spawn
    memberMaxDepth: 0
    maxMembers: 5
    toolPolicies:
      researcher:
        allow: [read, glob, grep, web_search, web_fetch]
      implementer:
        deny: [web_search]
      reviewer:
        allow: [read, glob, grep, bash]
```
Проверь YAML парсером и что существующие строки не сломаны.

4. Skills brooks-lint:
```bash
npx -y brooks-lint@1.9.1 install dsh
```

5. Склонируй vault (шаг 7) и скопируй инструменты из `_tools`:
```bash
mkdir -p ~/.local/share/obsidian-tools ~/.local/bin ~/.dsh/skills
cp <vault>/_tools/obsidian-tools/obsidian.mjs ~/.local/share/obsidian-tools/
cp <vault>/_tools/obsidian-tools/obsidian ~/.local/bin/obsidian
chmod +x ~/.local/share/obsidian-tools/obsidian.mjs ~/.local/bin/obsidian
cp -r <vault>/_tools/skills/dev-team ~/.dsh/skills/
cp -r <vault>/_tools/skills/obsidian ~/.dsh/skills/
```

6. Перезапусти DSH web (после согласования): останови `dsh web`, запусти снова, открой GUI и сделай hard-refresh. Проверь: в Plugins видны AgentTeams/better-sidebar/dsh-context/tool-worktree; в новом чате доступны `agent_teams_*` и `create_worktree`.

7. Obsidian и git
- Если Obsidian нет (Linux): скачай `.deb` из github.com/obsidianmd/obsidian-releases/releases/latest, распакуй без root: `dpkg-deb -x obsidian_<ver>_amd64.deb ~/Applications/obsidian/root`, бинарник `~/Applications/obsidian/root/opt/Obsidian/obsidian`; сделай `.desktop`-ярлык. macOS/Windows — официальный установщик.
- SSH-ключ: `ssh-keygen -t ed25519 -f ~/.ssh/id_ed25519_github -N "" -C "dsh-obsidian"`; добавь в `~/.ssh/config`:
```
Host github.com
  HostName github.com
  User git
  IdentityFile ~/.ssh/id_ed25519_github
  IdentitiesOnly yes
```
Покажи пользователю публичный ключ и попроси добавить: GitHub → Settings → SSH and GPG keys → New SSH key → Authentication Key. Дождись подтверждения.
- `git clone <URL> ~/ObsidianVault` (если путь другой — поправь config/skill).
- Открой папку в Obsidian, разреши community plugins, включи плагин **Git**, настрой автосинк: auto pull/commit/push по 10 минут, pull on boot = on, commit message `vault: {{date}}`.
- Проверь: измени Team-заметку → палитра → `Git: Commit-and-sync` → коммит появился на GitHub.

8. Генератор заметок — только если пользователь «публикатор»:
```bash
obsidian create --vault ~/ObsidianVault
obsidian project add <Имя> <путь> --description "…"
obsidian doctor
obsidian sync
```
Если не публикатор — `sync` НЕ запускай (перетрёт заметки других); достаточно чтения.

9. Итоговая проверка и отчёт
- `obsidian doctor`, `obsidian status --json`, `git -C ~/ObsidianVault status -sb` (чисто, ahead 0).
- Список плагинов DSH и версий; skills: dev-team, obsidian, brooks-*.
- Сообщи пользователю: как запускать (`obsidian open`, `/agent-teams`, «подключись к обсидиан»), что нужно от него (SSH-ключ, доступ к репозиторию, подтверждение restart).

Правила: не проси токены в чат; перед restart DSH и `obsidian sync` — подтверждение; не коммить секреты; чужие Team-заметки без просьбы не менять.
