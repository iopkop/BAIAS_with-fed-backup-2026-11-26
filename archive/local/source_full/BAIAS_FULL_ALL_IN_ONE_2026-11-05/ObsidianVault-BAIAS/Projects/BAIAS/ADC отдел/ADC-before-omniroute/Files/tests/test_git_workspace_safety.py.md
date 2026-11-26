---
project: "ADC-before-omniroute"
file: "tests/test_git_workspace_safety.py"
lang: "python"
size: 2692
lines: 65
mtime: "2026-10-29T20:47:25.000Z"
sha256: 4f44b27ef7c8aa2c
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_git_workspace_safety.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_git_workspace_safety.py`

```python
import subprocess

import pytest

from ai_dev_company.budget import BudgetController
from ai_dev_company.db import Database
from ai_dev_company.git_workspace import GitWorkspaceError, require_clean_workspace
from ai_dev_company.orchestrator import TaskOrchestrator
from ai_dev_company.service import CompanyService
from types import SimpleNamespace


class FakeExecutor:
    def __init__(self):
        self.called = False

    def available(self):
        return True

    def run_task(self, *args, **kwargs):
        self.called = True
        return SimpleNamespace(returncode=0, stdout="ok", stderr="", cost_usd=None,
                               cost_source="no_provider_usage", proxy_request_count=0)


def test_require_clean_workspace_rejects_operator_changes(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    root = tmp_path / "workspace"
    service = CompanyService(db, root)
    project = service.init_project("dirty-checkout")
    workspace = root / project
    (workspace / "operator-notes.txt").write_text("keep this change", encoding="utf-8")

    with pytest.raises(GitWorkspaceError, match="operator-owned files"):
        require_clean_workspace(workspace)

    executor = FakeExecutor()
    budget = BudgetController(db, 10, 70, 90, 5)
    orchestrator = TaskOrchestrator(db, root, SimpleNamespace(max_parallel_agents=1), budget, executor)
    task = service.create_plan(project)[0]
    with pytest.raises(GitWorkspaceError, match="operator-owned files"):
        orchestrator.run_task(project, task["id"], reserve_usd=0.1)
    assert executor.called is False
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM budget_reservations").fetchone()[0] == 0


def test_spec_extraction_stays_ignored_and_does_not_dirty_project_checkout(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    root = tmp_path / "workspace"
    spec = tmp_path / "requirements.md"
    spec.write_text("# Requirements\n\nBuild a local service.", encoding="utf-8")
    service = CompanyService(db, root)
    project = service.init_project("spec-isolation", spec)
    service.create_plan(project)
    workspace = root / project
    extracted = workspace / "input" / ".adc" / "spec.extracted.md"
    assert extracted.is_file()
    ignored = subprocess.run(["git", "check-ignore", "--quiet", str(extracted.relative_to(workspace))],
                             cwd=workspace, capture_output=True, check=False)
    assert ignored.returncode == 0
    status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"],
                            cwd=workspace, capture_output=True, text=True, check=True)
    assert status.stdout.strip() == ""
```
