---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/service.py"
lang: "python"
size: 3914
lines: 75
mtime: "2026-10-26T10:24:48.000Z"
sha256: cfd90b86b7777f1f
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/service.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/service.py`

```python
import re
import shutil
import uuid
from pathlib import Path
from .approvals import request_approval
from .planner import plan_project
from .specs import extract_spec_text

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
        with self.db.connect() as conn:
            existing = conn.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone()
            if existing:
                raise ValueError(f"Project already exists: {project_id}. Choose a different name or explicitly archive the existing project.")
            conn.execute("INSERT INTO projects(id,name,workspace,spec_path,status) VALUES(?,?,?,?,?)",
                         (project_id, name, str(workspace), stored_spec, "created"))
        self.db.event(project_id, "info", "project_created", f"Project created: {name}",
                     {"workspace": str(workspace), "spec_path": stored_spec})
        return project_id

    def create_plan(self, project_id: str):
        with self.db.connect() as conn:
            project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        if not project:
            raise ValueError(f"Project not found: {project_id}")
        spec_path = project["spec_path"]
        if spec_path:
            spec_text = extract_spec_text(Path(spec_path))
            extracted_path = Path(project["workspace"]) / "spec.extracted.md"
            extracted_path.write_text(spec_text + "\n", encoding="utf-8")
            self.db.event(project_id, "info", "spec_extracted", "Specification text extracted",
                          {"source": spec_path, "output": str(extracted_path), "characters": len(spec_text)})
        else:
            spec_text = "No specification attached. Build a generic project foundation."
        planned = plan_project(project["name"], spec_text)
        result = []
        with self.db.connect() as conn:
            conn.execute("DELETE FROM tasks WHERE project_id=?", (project_id,))
            for item in planned:
                task_id = uuid.uuid4().hex[:10]
                conn.execute("INSERT INTO tasks(id,project_id,title,description,role,status,risk) VALUES(?,?,?,?,?,'planned',?)",
                             (task_id, project_id, item.title, item.description, item.role, item.risk))
                result.append({"id": task_id, "title": item.title, "role": item.role, "risk": item.risk})
            conn.execute("UPDATE projects SET status='planned' WHERE id=?", (project_id,))
        self.db.event(project_id, "info", "plan_created", f"Created {len(result)} planned tasks")
        for task in result:
            if task["risk"] == "medium":
                request_approval(self.db, project_id, "architecture_change",
                                 f"Review before executing medium-risk task: {task['title']}", task["id"], "planner")
        return result
```
