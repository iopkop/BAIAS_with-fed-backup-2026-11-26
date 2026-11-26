---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/cli.py"
lang: "python"
size: 4191
lines: 74
mtime: "2026-10-26T10:24:48.000Z"
sha256: 5c2d1e2c85cfb380
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/cli.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/cli.py`

```python
import argparse
import json
from pathlib import Path
from .config import Settings
from .db import Database
from .service import CompanyService
from .approvals import decide_approval
from .budget import BudgetController

def main():
    parser = argparse.ArgumentParser(prog="adc")
    sub = parser.add_subparsers(dest="command", required=True)
    init = sub.add_parser("init")
    init.add_argument("--name", required=True)
    init.add_argument("--spec", type=Path)
    plan = sub.add_parser("plan")
    plan.add_argument("project_id")
    extract = sub.add_parser("extract-spec", help="Extract a project's source specification into workspace/spec.extracted.md")
    extract.add_argument("project_id")
    status = sub.add_parser("status")
    status.add_argument("project_id")
    approvals = sub.add_parser("approvals")
    approvals.add_argument("project_id")
    approve = sub.add_parser("approve")
    approve.add_argument("project_id")
    approve.add_argument("approval_id")
    approve.add_argument("--by", required=True)
    approve.add_argument("--reject", action="store_true")
    args = parser.parse_args()

    settings = Settings.from_env()
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    db = Database(settings.data_dir / "adc.sqlite3")
    service = CompanyService(db, settings.workspace_dir)

    if args.command == "init":
        project_id = service.init_project(args.name, args.spec)
        print(json.dumps({"project_id": project_id, "workspace": str(settings.workspace_dir / project_id)}, indent=2))
    elif args.command == "plan":
        print(json.dumps(service.create_plan(args.project_id), ensure_ascii=False, indent=2))
    elif args.command == "extract-spec":
        with db.connect() as conn:
            project = conn.execute("SELECT spec_path,workspace FROM projects WHERE id=?", (args.project_id,)).fetchone()
        if not project:
            raise SystemExit(f"Project not found: {args.project_id}")
        if not project["spec_path"]:
            raise SystemExit("No specification attached to this project.")
        from .specs import extract_spec_text
        output = Path(project["workspace"]) / "spec.extracted.md"
        text = extract_spec_text(Path(project["spec_path"]))
        output.write_text(text + "\n", encoding="utf-8")
        db.event(args.project_id, "info", "spec_extracted", "Specification text extracted",
                 {"source": project["spec_path"], "output": str(output), "characters": len(text)})
        print(json.dumps({"output": str(output), "characters": len(text)}, ensure_ascii=False, indent=2))
    elif args.command == "status":
        with db.connect() as conn:
            project = conn.execute("SELECT * FROM projects WHERE id=?", (args.project_id,)).fetchone()
            if not project:
                raise SystemExit(f"Project not found: {args.project_id}")
            tasks = conn.execute("SELECT id,title,role,status,risk FROM tasks WHERE project_id=?", (args.project_id,)).fetchall()
            pending = conn.execute("SELECT COUNT(*) n FROM approvals WHERE project_id=? AND status='pending'", (args.project_id,)).fetchone()["n"]
        budget = BudgetController(db, settings.monthly_budget_usd, settings.budget_warn_percent, settings.budget_pause_percent).status()
        print(json.dumps({"project": dict(project), "tasks": [dict(x) for x in tasks], "pending_approvals": pending,
                          "budget": {"spent_usd": budget.spent_usd, "budget_usd": budget.budget_usd,
                                     "percent": round(budget.percent, 2), "can_start_new_task": budget.can_start_new_task,
                                     "warning": budget.warning}}, ensure_ascii=False, indent=2))
    elif args.command == "approvals":
        with db.connect() as conn:
            rows = conn.execute("SELECT * FROM approvals WHERE project_id=? ORDER BY created_at", (args.project_id,)).fetchall()
        print(json.dumps([dict(row) for row in rows], ensure_ascii=False, indent=2))
    elif args.command == "approve":
        decide_approval(db, args.project_id, args.approval_id, not args.reject, args.by)
        print("rejected" if args.reject else "approved")
```
