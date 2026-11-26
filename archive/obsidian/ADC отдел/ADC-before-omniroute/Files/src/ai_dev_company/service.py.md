---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/service.py"
lang: "python"
size: 8104
lines: 130
mtime: "2026-10-29T20:48:51.000Z"
sha256: 581161f9ebe20374
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/service.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/service.py`

```python
import json
import re
import shutil
import uuid
from pathlib import Path
from .approvals import request_approval
from .planner import plan_project
from .specs import extract_spec_text
from .git_workspace import ensure_git_repository

def slugify(name: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]+", "-", name.strip()).strip("-").lower() or "project"

class CompanyService:
    def __init__(self, db, workspace_dir: Path):
        self.db = db
        self.workspace_dir = workspace_dir.resolve()
        self.workspace_dir.mkdir(parents=True, exist_ok=True)

    def init_project(self, name: str, spec_path: Path | None = None) -> str:
        project_id = slugify(name)
        workspace = (self.workspace_dir / project_id).resolve()
        if self.workspace_dir not in workspace.parents:
            raise ValueError("Invalid project name")
        # Check the database before touching the filesystem: a duplicate init must never
        # overwrite the saved specification or files of an existing project.
        with self.db.connect() as conn:
            existing = conn.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone()
        if existing:
            raise ValueError(f"Project already exists: {project_id}. Choose a different name or explicitly archive the existing project.")
        if workspace.exists() and any(workspace.iterdir()):
            raise ValueError(f"Workspace already exists and is not empty: {workspace}; inspect it before reusing")
        workspace.mkdir(parents=True, exist_ok=True)
        stored_spec = None
        if spec_path:
            source = spec_path.expanduser().resolve()
            if not source.is_file():
                raise FileNotFoundError(source)
            dest_dir = workspace / "input"
            dest_dir.mkdir(exist_ok=True)
            dest = dest_dir / source.name
            if source != dest.resolve():
                shutil.copy2(source, dest)
            stored_spec = str(dest)
        try:
            checkpoint = ensure_git_repository(workspace)
        except Exception:
            # Retain the workspace for inspection, but do not register a project that
            # cannot provide the rollback/checkpoint foundation expected by the runner.
            raise
        with self.db.connect() as conn:
            conn.execute("INSERT INTO projects(id,name,workspace,spec_path,status) VALUES(?,?,?,?,?)",
                         (project_id, name, str(workspace), stored_spec, "created"))
        self.db.event(project_id, "info", "project_created", f"Project created: {name}",
                     {"workspace": str(workspace), "spec_path": stored_spec, "git_head": checkpoint})
        return project_id

    def create_plan(self, project_id: str):
        with self.db.connect() as conn:
            project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise ValueError(f"Project not found: {project_id}")
        spec_path = project["spec_path"]
        if spec_path:
            spec_text = extract_spec_text(Path(spec_path))
            # Keep machine-generated extraction inside the ignored input tree, so it
            # remains readable by the coding agent without polluting the user's Git commits.
            extracted_path = Path(project["workspace"]) / "input" / ".adc" / "spec.extracted.md"
            extracted_path.parent.mkdir(parents=True, exist_ok=True)
            extracted_path.write_text(spec_text + "\n", encoding="utf-8")
            self.db.event(project_id, "info", "spec_extracted", "Specification text extracted",
                          {"source": spec_path, "output": str(extracted_path), "characters": len(spec_text)})
        else:
            spec_text = "No specification attached. Build a generic project foundation."
        planned = plan_project(project["name"], spec_text)
        result = []
        with self.db.connect() as conn:
            existing = conn.execute("SELECT id,title,role,risk FROM tasks WHERE project_id=? ORDER BY created_at", (project_id,)).fetchall()
            if existing:
                # A repeated `plan` is read-only: never delete completed/running work or approval history.
                return [{"id": row["id"], "title": row["title"], "role": row["role"], "risk": row["risk"]} for row in existing]
            for item in planned:
                task_id = uuid.uuid4().hex[:10]
                conn.execute("INSERT INTO tasks(id,project_id,title,description,role,status,risk,depends_on_json,acceptance_criteria_json,plan_source) VALUES(?,?,?,?,?,'planned',?,?,?,?)",
                             (task_id, project_id, item.title, item.description, item.role, item.risk,
                              "[]", json.dumps(list(item.acceptance_criteria), ensure_ascii=False), "rules"))
                result.append({"id": task_id, "title": item.title, "role": item.role, "risk": item.risk})
            conn.execute("UPDATE projects SET status='planned' WHERE id=?", (project_id,))
        self.db.event(project_id, "info", "plan_created", f"Created {len(result)} planned tasks")
        for task in result:
            if task["risk"] in {"medium", "high", "critical"}:
                request_approval(self.db, project_id, "task_execution",
                                 f"Review before executing {task['risk']}-risk task: {task['title']}", task["id"], "planner")
        return result

    def create_plan_from_ai(self, project_id: str, ai_plan):
        """Persist a validated AI CEO plan without overwriting an existing task history."""
        with self.db.connect() as conn:
            project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
            if not project:
                raise ValueError(f"Project not found: {project_id}")
            existing = conn.execute("SELECT id FROM tasks WHERE project_id=? LIMIT 1", (project_id,)).fetchone()
            if existing:
                raise ValueError("A plan already exists for this project; refusing to overwrite task history")
            ids = [uuid.uuid4().hex[:10] for _ in ai_plan.tasks]
            result = []
            for index, item in enumerate(ai_plan.tasks):
                dependency_ids = [ids[dep] for dep in item.depends_on]
                conn.execute(
                    "INSERT INTO tasks(id,project_id,title,description,role,status,risk,depends_on_json,acceptance_criteria_json,plan_source,model_id,model_reason) VALUES(?,?,?,?,?, 'planned', ?, ?, ?, 'ai_ceo', ?, ?)",
                    (ids[index], project_id, item.title, item.description, item.role, item.risk,
                     json.dumps(dependency_ids), json.dumps(list(item.acceptance_criteria), ensure_ascii=False),
                     item.model_id, item.model_reason),
                )
                result.append({"id": ids[index], "title": item.title, "description": item.description,
                               "role": item.role, "risk": item.risk, "depends_on": dependency_ids,
                               "acceptance_criteria": list(item.acceptance_criteria),
                               "model_id": item.model_id, "model_reason": item.model_reason})
            conn.execute("UPDATE projects SET status='planned' WHERE id=?", (project_id,))
        self.db.event(project_id, "info", "ai_ceo_plan_created", "AI CEO created an implementation plan",
                      {"summary": ai_plan.summary, "model": ai_plan.model, "cost_usd": ai_plan.cost_usd,
                       "task_count": len(result), "plan_source": "ai_ceo",
                       "task_model_assignments": [{"task_id": row["id"], "model_id": row["model_id"],
                                                   "reason": row["model_reason"]} for row in result]})
        for task in result:
            if task["risk"] in {"medium", "high", "critical"}:
                request_approval(self.db, project_id, "task_execution",
                                 f"Review before executing {task['risk']}-risk task: {task['title']}", task["id"], "ai_ceo")
        return result
```
