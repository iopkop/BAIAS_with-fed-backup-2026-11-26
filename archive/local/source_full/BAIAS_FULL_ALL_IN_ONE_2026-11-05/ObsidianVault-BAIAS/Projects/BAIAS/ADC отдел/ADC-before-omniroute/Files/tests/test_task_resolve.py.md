---
project: "ADC-before-omniroute"
file: "tests/test_task_resolve.py"
lang: "python"
size: 2757
lines: 60
mtime: "2026-10-29T20:47:31.000Z"
sha256: ba0f0375ecb772f4
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_task_resolve.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_task_resolve.py`

```python
import json
import os
import subprocess
import sys
from pathlib import Path

from ai_dev_company.db import Database
from ai_dev_company.service import CompanyService


def _prepare(tmp_path):
    data_dir = tmp_path / "data"
    workspace_dir = tmp_path / "workspace"
    db = Database(data_dir / "adc.sqlite3")
    service = CompanyService(db, workspace_dir)
    project_id = service.init_project("resolve-me")
    tasks = service.create_plan(project_id)
    task_id = tasks[0]["id"]
    with db.connect() as conn:
        conn.execute("UPDATE tasks SET status='merge_conflict' WHERE id=?", (task_id,))
    return db, workspace_dir, project_id, task_id


def _cli(tmp_path, *args):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    for key in ("OPENROUTER_API_KEY", "ADC_OPENROUTER_ENABLED", "ADC_OPENCODE_ENABLED",
                "ADC_MODEL_ROUTES_JSON", "ADC_OPENCODE_MODEL"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(root / "src")
    env["ADC_DATA_DIR"] = str(tmp_path / "data")
    env["ADC_WORKSPACE_DIR"] = str(tmp_path / "workspace")
    return subprocess.run([sys.executable, "-m", "ai_dev_company.cli", *args], cwd=tmp_path,
                          env=env, text=True, capture_output=True, check=False, timeout=25)


def test_task_resolve_requires_clean_main_workspace_and_human_reason(tmp_path):
    db, workspace_dir, project_id, task_id = _prepare(tmp_path)
    workspace = workspace_dir / project_id
    (workspace / "unreviewed.txt").write_text("not merged", encoding="utf-8")
    dirty = _cli(tmp_path, "task-resolve", project_id, task_id, "--by", "operator", "--reason", "reviewed changes")
    assert dirty.returncode != 0
    with db.connect() as conn:
        status = conn.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
    assert status == "merge_conflict"

    (workspace / "unreviewed.txt").unlink()
    # A clean main checkout still requires explicit human attribution and reason.
    result = _cli(tmp_path, "task-resolve", project_id, task_id, "--by", "operator", "--reason", "Merged and manually reviewed")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "completed"
    assert "human attestation" in payload["note"].lower()
    with db.connect() as conn:
        status = conn.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()[0]
        event = conn.execute("SELECT event_type,details_json FROM events WHERE project_id=? ORDER BY id DESC LIMIT 1", (project_id,)).fetchone()
    assert status == "completed"
    assert event["event_type"] == "task_human_resolved"
    assert json.loads(event["details_json"])["verification"] == "human_attestation_not_automated"
```
