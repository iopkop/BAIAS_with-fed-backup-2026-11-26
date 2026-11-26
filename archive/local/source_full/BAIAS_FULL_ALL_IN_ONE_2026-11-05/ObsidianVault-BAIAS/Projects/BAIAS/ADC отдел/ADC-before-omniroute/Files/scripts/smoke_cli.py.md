---
project: "ADC-before-omniroute"
file: "scripts/smoke_cli.py"
lang: "python"
size: 4489
lines: 86
mtime: "2026-10-26T16:59:54.000Z"
sha256: 49a216ceb3d493cb
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# scripts/smoke_cli.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `scripts/smoke_cli.py`

```python
"""Reproducible offline smoke test for the CLI's local B2B and backup workflow."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    temp = Path(tempfile.mkdtemp(prefix="adc-smoke-"))
    (temp / "input").mkdir()
    (temp / "backups").mkdir()
    (temp / "exports").mkdir()
    shutil.copy2(ROOT / "examples/icp.sample.json", temp / "input/icp.json")
    shutil.copy2(ROOT / "examples/leads.sample.csv", temp / "input/leads.csv")
    env = os.environ.copy()
    env.update({
        "ADC_DATA_DIR": str(temp / "data"),
        "ADC_WORKSPACE_DIR": str(temp / "workspace"),
        "ADC_OPENROUTER_ENABLED": "false",
        "ADC_OPENCODE_ENABLED": "false",
        "PYTHONPATH": str(ROOT / "src"),
    })

    def run(*args: object, parse_json: bool = False):
        command = [sys.executable, "-m", "ai_dev_company.cli", *map(str, args)]
        result = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True, timeout=30)
        if result.returncode:
            raise RuntimeError(f"Command failed (exit {result.returncode}): {command}\n{result.stdout}\n{result.stderr}")
        return json.loads(result.stdout) if parse_json else result.stdout

    try:
        run("--help")
        project = run("init", "--name", "b2b-finder", "--spec", ROOT / "examples/b2b-client-finder-spec.md", parse_json=True)
        tasks = run("plan", project["project_id"], parse_json=True)
        repeated_plan = run("plan", project["project_id"], parse_json=True)
        assert [task["id"] for task in tasks] == [task["id"] for task in repeated_plan]

        imported = run("leads-import", project["project_id"], temp / "input/leads.csv",
                       "--icp", temp / "input/icp.json", parse_json=True)
        duplicate = run("leads-import", project["project_id"], temp / "input/leads.csv",
                        "--icp", temp / "input/icp.json", parse_json=True)
        assert (imported["rows"], imported["added"], imported["sources_added"]) == (2, 2, 2)
        assert (duplicate["added"], duplicate["duplicates"], duplicate["sources_added"]) == (0, 2, 0)
        leads = run("leads-list", project["project_id"], parse_json=True)
        assert len(leads) == 2 and all(lead["score_reasons"] for lead in leads)
        assert all(lead["qualification"] == "qualified" for lead in leads)

        run("lead-status", project["project_id"], "1", "--status", "verified", "--by", "smoke-test")
        run("lead-status", project["project_id"], "1", "--status", "qualified", "--by", "smoke-test")
        draft = run("lead-draft", project["project_id"], "1", "--product-category", "industrial-sensors",
                    "--language", "en", parse_json=True)
        assert draft["status"] == "pending_review" and draft["sent"] is False
        run("draft-approve", project["project_id"], draft["id"], "--by", "smoke-test")
        report = run("report", project["project_id"], parse_json=True)
        assert report["leads"]["total"] == 2
        assert report["draft_statuses"]["approved"] == 1
        assert report["outbound_delivery"].startswith("not implemented")
        run("leads-export", project["project_id"], "--output", temp / "exports/leads.csv", parse_json=True)
        assert (temp / "exports/leads.csv").is_file()

        backup = temp / "backups/backup.sqlite3"
        run("backup", "--output", backup, parse_json=True)
        shutil.move(temp / "data/adc.sqlite3", temp / "data/adc-before-restore.sqlite3")
        run("restore", "--backup", backup, "--confirm", parse_json=True)
        restored = run("status", project["project_id"], parse_json=True)
        assert len(restored["tasks"]) == len(tasks)
        print("SMOKE RESULT=PASS")
        print(f"PROJECT_ID={project['project_id']}; TASKS={len(tasks)}; LEADS=2; QUALIFIED={report['leads']['qualified']}; APPROVED_DRAFTS={report['draft_statuses']['approved']}")
        print("Assertions: idempotent planning, CSV provenance and dedup, ICP score explanations, human status changes, draft approval, export, SQLite backup/restore.")
        print("External API calls: none. OpenCode invoked: no. Message sender invoked: no.")
        return 0
    except Exception as exc:
        print(f"SMOKE RESULT=FAIL\n{type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
```
