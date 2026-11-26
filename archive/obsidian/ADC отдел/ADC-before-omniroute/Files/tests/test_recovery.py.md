---
project: "ADC-before-omniroute"
file: "tests/test_recovery.py"
lang: "python"
size: 5483
lines: 96
mtime: "2026-10-29T20:47:27.000Z"
sha256: 35bb66fcc8023107
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_recovery.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_recovery.py`

```python
from types import SimpleNamespace

import pytest

from ai_dev_company.budget import BudgetController
from ai_dev_company.db import Database
from ai_dev_company.recovery import RecoveryError, recover_interrupted_work
from ai_dev_company.service import CompanyService


def test_recovery_marks_stale_runs_failed_and_keeps_unknown_budget_reserved(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    service = CompanyService(db, tmp_path / "workspace")
    project = service.init_project("recover-after-crash")
    task = service.create_plan(project)[0]
    budget = BudgetController(db, 10, 70, 90, 5)
    reservation_id = budget.reserve(project, 0.25, "opencode", f"OpenCode task {task['id']}; test reservation")
    with db.connect() as conn:
        conn.execute("UPDATE tasks SET status='running' WHERE id=?", (task["id"],))
        conn.execute("INSERT INTO agent_runs(id,project_id,task_id,role,status,error,created_at) VALUES('stale-run',?,?,?,'running',NULL,datetime('now','-2 hours'))",
                     (project, task["id"], "developer"))
        conn.execute("UPDATE budget_reservations SET created_at=datetime('now','-2 hours') WHERE id=?", (reservation_id,))

    recovered = recover_interrupted_work(db, project, older_than_minutes=60, by="operator")
    assert recovered["tasks_marked_failed"] == 1
    assert recovered["runs_marked_failed"] == 1
    assert recovered["reservations_marked_unknown"] == 1
    with db.connect() as conn:
        task_status = conn.execute("SELECT status FROM tasks WHERE id=?", (task["id"],)).fetchone()[0]
        run = conn.execute("SELECT status,error FROM agent_runs WHERE id='stale-run'").fetchone()
        reservation = conn.execute("SELECT status,reserved_usd FROM budget_reservations WHERE id=?", (reservation_id,)).fetchone()
        event = conn.execute("SELECT event_type,details_json FROM events WHERE project_id=? ORDER BY id DESC LIMIT 1", (project,)).fetchone()
    assert task_status == "failed"
    assert run["status"] == "failed" and "usage may be unknown" in run["error"]
    assert reservation["status"] == "unknown" and reservation["reserved_usd"] == pytest.approx(0.25)
    assert budget.status().reserved_usd == pytest.approx(0.25)
    assert event["event_type"] == "interrupted_work_recovered"


def test_recovery_requires_sensible_age_and_operator(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    service = CompanyService(db, tmp_path / "workspace")
    project = service.init_project("recover-validation")
    with pytest.raises(ValueError, match="at least 5"):
        recover_interrupted_work(db, project, older_than_minutes=1, by="operator")
    with pytest.raises(ValueError, match="operator identity"):
        recover_interrupted_work(db, project, older_than_minutes=60, by="  ")
    with pytest.raises(RecoveryError, match="Project not found"):
        recover_interrupted_work(db, "missing", older_than_minutes=60, by="operator")


def test_unknown_reservation_can_only_be_reconciled_after_human_billing_review(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    service = CompanyService(db, tmp_path / "workspace")
    project = service.init_project("reconcile-budget")
    budget = BudgetController(db, 10, 70, 90, 5)
    reservation_id = budget.reserve(project, 0.5, "openrouter", "uncertain model call")
    with db.connect() as conn:
        conn.execute("UPDATE budget_reservations SET status='unknown' WHERE id=?", (reservation_id,))

    with pytest.raises(ValueError, match="Operator and billing-reconciliation"):
        budget.reconcile_unknown(reservation_id, 0.2, by="", reason="checked")
    result = budget.reconcile_unknown(reservation_id, 0.2, by="operator", reason="checked provider usage page")
    assert result["actual_usd"] == pytest.approx(0.2)
    assert "Human attestation" in result["note"]
    state = budget.status()
    assert state.reserved_usd == pytest.approx(0.0)
    assert state.spent_usd == pytest.approx(0.2)
    with db.connect() as conn:
        reservation = conn.execute("SELECT status,actual_usd FROM budget_reservations WHERE id=?", (reservation_id,)).fetchone()
        spend = conn.execute("SELECT amount_usd,purpose FROM spend WHERE project_id=?", (project,)).fetchone()
        event = conn.execute("SELECT event_type FROM events WHERE project_id=? ORDER BY id DESC LIMIT 1", (project,)).fetchone()
    assert reservation["status"] == "settled" and reservation["actual_usd"] == pytest.approx(0.2)
    assert spend["amount_usd"] == pytest.approx(0.2) and "checked provider usage page" in spend["purpose"]
    assert event["event_type"] == "budget_reservation_reconciled"


def test_recover_cli_requires_explicit_confirmation(tmp_path):
    import os
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    for key in ("OPENROUTER_API_KEY", "ADC_OPENROUTER_ENABLED", "ADC_OPENCODE_ENABLED",
                "ADC_MODEL_ROUTES_JSON", "ADC_OPENCODE_MODEL"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(root / "src")
    env["ADC_DATA_DIR"] = str(tmp_path / "data")
    env["ADC_WORKSPACE_DIR"] = str(tmp_path / "workspace")
    result = subprocess.run([sys.executable, "-m", "ai_dev_company.cli", "recover", "missing-project",
                            "--by", "operator"], cwd=tmp_path, env=env, text=True, capture_output=True, check=False, timeout=25)
    assert result.returncode == 2
    assert "--confirm" in result.stderr
```
