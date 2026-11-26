---
project: "ADC-before-omniroute"
file: "tests/test_backup_agents.py"
lang: "python"
size: 1362
lines: 33
mtime: "2026-10-29T20:47:30.000Z"
sha256: 6024c20acab38334
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_backup_agents.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_backup_agents.py`

```python
from pathlib import Path
import pytest

from ai_dev_company.agents import AgentRegistry
from ai_dev_company.backup import backup_database, restore_database
from ai_dev_company.db import Database
from ai_dev_company.service import CompanyService


def test_backup_and_restore_integrity(tmp_path):
    data = tmp_path / "data.sqlite3"
    db = Database(data)
    CompanyService(db, tmp_path / "workspace").init_project("before-backup")
    backup = backup_database(data, tmp_path / "backups" / "backup.sqlite3")
    with pytest.raises(FileExistsError):
        backup_database(data, backup)
    with pytest.raises(PermissionError):
        restore_database(backup, tmp_path / "restored.sqlite3")
    restored = restore_database(backup, tmp_path / "restored.sqlite3", confirm=True)
    restored_db = Database(restored)
    with restored_db.connect() as conn:
        assert conn.execute("SELECT name FROM projects").fetchone()[0] == "before-backup"


def test_agent_roles_are_dynamic_but_least_privilege_by_default():
    registry = AgentRegistry()
    definition = registry.get("custom_web_research")
    assert definition.role == "custom_web_research"
    assert definition.can_edit_files is False
    assert definition.can_run_commands is False
    assert definition.can_use_external_services is False
    assert registry.get("developer").can_edit_files is True
```
