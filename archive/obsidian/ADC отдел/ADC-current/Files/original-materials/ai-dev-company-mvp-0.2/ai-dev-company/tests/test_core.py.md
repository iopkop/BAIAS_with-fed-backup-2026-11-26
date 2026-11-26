---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/tests/test_core.py"
lang: "python"
size: 2986
lines: 73
mtime: "2026-10-26T10:24:48.000Z"
sha256: c54e95f9dba72478
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/tests/test_core.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/tests/test_core.py`

```python
import pytest
from ai_dev_company.db import Database
from ai_dev_company.service import CompanyService
from ai_dev_company.approvals import request_approval, decide_approval
from ai_dev_company.budget import BudgetController
from ai_dev_company.security import ensure_within_workspace, validate_command, SecurityError

def setup(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    service = CompanyService(db, tmp_path / "workspace")
    return db, service

def test_project_and_plan(tmp_path):
    db, service = setup(tmp_path)
    spec = tmp_path / "spec.md"
    spec.write_text("CRM для клиентов, резервное копирование", encoding="utf-8")
    project = service.init_project("B2B Finder", spec)
    tasks = service.create_plan(project)
    assert project == "b2b-finder"
    assert len(tasks) >= 6
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project,)).fetchone()[0] == len(tasks)

def test_approval_flow(tmp_path):
    db, service = setup(tmp_path)
    project = service.init_project("demo")
    approval_id = request_approval(db, project, "production_deploy", "deploy")
    decide_approval(db, project, approval_id, True, "owner")
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM approvals WHERE id=?", (approval_id,)).fetchone()[0] == "approved"

def test_budget_guard(tmp_path):
    db, _ = setup(tmp_path)
    controller = BudgetController(db, 100, 70, 90)
    controller.record("demo", 91, "test", "test spend")
    assert not controller.status().can_start_new_task
    assert controller.status().warning

def test_path_escape_is_rejected(tmp_path):
    root = tmp_path / "workspace"
    root.mkdir()
    with pytest.raises(SecurityError):
        ensure_within_workspace(tmp_path / "outside", root)

def test_command_allowlist_and_shell_block():
    assert validate_command("pytest -q", ("pytest",)) == ["pytest", "-q"]
    with pytest.raises(SecurityError):
        validate_command("rm -rf /", ("pytest",))
    with pytest.raises(SecurityError):
        validate_command("pytest && echo bad", ("pytest",))


def test_duplicate_project_is_not_overwritten(tmp_path):
    db, service = setup(tmp_path)
    service.init_project("demo")
    with pytest.raises(ValueError, match="already exists"):
        service.init_project("demo")


def test_spec_extraction_markdown(tmp_path):
    from ai_dev_company.specs import extract_spec_text
    spec = tmp_path / "requirements.md"
    spec.write_text("# Requirements\n\nThe system must preserve audit logs.", encoding="utf-8")
    assert "preserve audit logs" in extract_spec_text(spec)


def test_spec_extraction_rejects_unsupported_format(tmp_path):
    from ai_dev_company.specs import extract_spec_text, SpecExtractionError
    spec = tmp_path / "requirements.bin"
    spec.write_bytes(b"\x00\x01")
    with pytest.raises(SpecExtractionError, match="Unsupported"):
        extract_spec_text(spec)
```
