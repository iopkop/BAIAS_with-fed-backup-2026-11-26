---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/recovery.py"
lang: "python"
size: 3612
lines: 76
mtime: "2026-10-26T14:53:38.000Z"
sha256: cdc8ba554094e69d
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/recovery.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/recovery.py`

```python
"""Explicit recovery of stale in-flight work after an operator confirms the process stopped."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


class RecoveryError(RuntimeError):
    pass


def recover_interrupted_work(db, project_id: str, *, older_than_minutes: int, by: str) -> dict:
    """Fail stale running tasks and retain ambiguous provider spend as unknown.

    This deliberately requires an explicit CLI confirmation from the operator. It must only
    be called after ensuring no live ADC worker is still executing the affected project.
    """
    minutes = int(older_than_minutes)
    operator = str(by).strip()
    if minutes < 5:
        raise ValueError("older_than_minutes must be at least 5 to avoid interrupting active work")
    if not operator:
        raise ValueError("An operator identity is required for recovery audit")
    cutoff = (datetime.now(timezone.utc) - timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")
    task_ids: set[str] = set()
    task_ids_marked_failed: set[str] = set()
    run_ids: list[str] = []
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        project = conn.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise RecoveryError(f"Project not found: {project_id}")
        stale_runs = conn.execute(
            "SELECT id,task_id FROM agent_runs WHERE project_id=? AND status='running' AND created_at<=? ORDER BY created_at",
            (project_id, cutoff),
        ).fetchall()
        for row in stale_runs:
            run_ids.append(row["id"])
            if row["task_id"]:
                task_ids.add(row["task_id"])
            conn.execute(
                "UPDATE agent_runs SET status='failed',error=? WHERE id=? AND status='running'",
                ("Marked interrupted by operator recovery; provider usage may be unknown. Inspect logs and billing before retrying.", row["id"]),
            )
        for task_id in sorted(task_ids):
            cursor = conn.execute("UPDATE tasks SET status='failed' WHERE project_id=? AND id=? AND status='running'",
                                  (project_id, task_id))
            if cursor.rowcount == 1:
                task_ids_marked_failed.add(task_id)
        unknown_rows = conn.execute(
            "SELECT id FROM budget_reservations WHERE project_id=? AND status='pending' AND created_at<=?",
            (project_id, cutoff),
        ).fetchall()
        reservation_ids = [row["id"] for row in unknown_rows]
        if reservation_ids:
            marks = ",".join("?" for _ in reservation_ids)
            conn.execute(
                f"UPDATE budget_reservations SET status='unknown',settled_at=CURRENT_TIMESTAMP WHERE id IN ({marks}) AND status='pending'",
                reservation_ids,
            )
    result = {
        "project_id": project_id,
        "older_than_minutes": minutes,
        "cutoff_utc": cutoff,
        "tasks_marked_failed": len(task_ids_marked_failed),
        "runs_marked_failed": len(run_ids),
        "reservations_marked_unknown": len(reservation_ids),
        "run_ids": run_ids,
        "reservation_ids": reservation_ids,
        "verified_by_operator": operator,
        "note": "No task was automatically replayed. Unknown reservations remain charged against the local budget until reconciled against provider billing.",
    }
    db.event(project_id, "warning", "interrupted_work_recovered",
             "Operator marked stale in-flight work as interrupted after restart",
             result)
    return result
```
