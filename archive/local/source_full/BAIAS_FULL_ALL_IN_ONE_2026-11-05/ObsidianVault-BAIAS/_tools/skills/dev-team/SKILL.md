---
name: dev-team
description: "Регламент многоагентной разработки в DSH: сколько агентов брать под задачу, какие роли и tool_policy, как строить DAG, критерии приёмки и quality gates. Использовать для фич, рефакторингов, аудитов и багфиксов, затрагивающих несколько файлов, когда нужна структурированная командная работа."
whenToUse: "Пользователь просит реализовать, отревьюить или исследовать задачу, которая затрагивает несколько файлов/модулей, либо явно просит собрать команду агентов под задачу. Не использовать для правок в 1-2 файлах и простых вопросов."
user-invocable: true
---

# Dev Team: размер команды и порядок работы

## 1. Выбери размер команды (не больше 5 членов)

| Задача | Членов | Роли |
|---|---|---|
| Вопрос, правка 1–2 файлов | 0 | Lead сам |
| Мелкий фикс/фича | 1–2 | implementer (+ reviewer, если риск) |
| Средняя фича + тесты | 3 | planner/architect, implementer, tester+reviewer |
| Крупная фича/рефакторинг | 4–5 | architect, 2 implementer (разные scope/worktree), tester, reviewer |
| Исследование/аудит | 2–4 | 2–3 researcher (read-only) + synthesizer |
| Баг в проде | 2–3 | investigator, fixer, verifier |

Если сомневаешься — бери меньше. Каждый член — отдельный контекст и отдельный расход токенов.

## 2. Роли и tool_policy

- **captain (Lead)** — план, приёмка, интеграция. Не пишет код, если есть implementer.
- **researcher** — только чтение: `tool_policy: researcher` (read/glob/grep/web).
- **implementer** — пишет код в своём scope: `tool_policy: implementer` (без web_search).
- **tester** — запускает проверки, фиксирует evidence; писать код не должен.
- **reviewer** — `tool_policy: reviewer` (read/glob/grep/bash, без write/edit), не автор кода, выносит `verdict: pass | needs_revision`.

## 3. Порядок работы

1. **Plan** — `agent_teams_create` с `approval: "required"`, roster + DAG задач. Показать план пользователю и закончить ход; не апрувить самому.
2. **Approve** — только после явного согласия пользователя (`agent_teams_approve`).
3. **Research** — параллельно, read-only researcher'ы.
4. **Implement** — непересекающиеся scope; при пересечении путей — `create_worktree` на каждого писателя.
5. **Verify** — команды из `verify` задачи, результат в evidence; без evidence задача не закрывается.
6. **Review** — отдельный агент, `kind: review`, verdict pass/needs_revision с findings.
7. **Integrate** — слияние, итоговый отчёт, `agent_teams_delete` (архив).

## 4. Жёсткие правила

- Один писатель на путь/модуль. Scope фиксируется в задаче (`inScope`/`outOfScope`).
- У каждой quality-задачи есть `objective`, `acceptance`, `verify`; у implementation/repair — ещё `inScope`.
- Зависимости — через `dependencies`; не запускать downstream до завершения предков.
- Конкурентность 2–3 (максимум 4), не 8–10.
- Модели: captain/architect/reviewer — сильная; implementer'ы — `deepseek-flash`.
- Не смешивать два движка координации (AgentTeams и swarm-orchestrator) в одном проекте.
- Не смешивать нативные `spawn_teammate`/`team_task_*` и `agent_teams_*` в одной задаче.
- `.agent-teams/` — в `.gitignore`.

## 5. Шаблон запроса

«Use AgentTeams: спланируй roster и DAG для <задача>, покажи план и жди approve. Researcher'ы read-only, implementer'ы в отдельных worktree, reviewer проверяет tests+diff, evidence обязателен. Максимум 4 членов.»

## 6. Obsidian (командный vault)
После завершения этапа или всей задачи обнови в vault:
- `Projects/<name>/Team/Status.md` — этап, сделано, дальше, риски;
- `Projects/<name>/Team/Tasks.md` — закрытые/новые задачи;
- при необходимости `Decisions.md` — принятые решения.
Затем `obsidian sync` (если менялись файлы кода) и `obsidian git-sync` (если настроен remote).
Путь к vault: `obsidian path`. Детали — в skill `obsidian`.
