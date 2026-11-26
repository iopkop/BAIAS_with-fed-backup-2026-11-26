---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/backup.py"
lang: "python"
size: 2275
lines: 55
mtime: "2026-10-26T10:04:22.000Z"
sha256: 53c917fcbd96d903
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/backup.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/backup.py`

```python
"""SQLite backup and restore helpers using the SQLite online backup API."""
from pathlib import Path
import sqlite3


def backup_database(source: Path, destination: Path) -> Path:
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    if source == destination:
        raise ValueError("Backup destination must differ from source database")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        raise FileExistsError(destination)
    src = sqlite3.connect(source, timeout=30)
    dst = sqlite3.connect(destination, timeout=30)
    try:
        src.backup(dst)
        check = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError(f"Backup integrity check failed: {check}")
    finally:
        dst.close()
        src.close()
    return destination


def restore_database(backup_path: Path, destination: Path, *, confirm: bool = False) -> Path:
    backup_path, destination = Path(backup_path).resolve(), Path(destination).resolve()
    if not confirm:
        raise PermissionError("Restore is destructive; pass explicit --confirm after taking a backup")
    if not backup_path.is_file():
        raise FileNotFoundError(backup_path)
    if backup_path == destination:
        raise ValueError("Restore source and destination must differ")
    check_conn = sqlite3.connect(backup_path)
    try:
        check = check_conn.execute("PRAGMA integrity_check").fetchone()[0]
        tables = {r[0] for r in check_conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if check != "ok" or "projects" not in tables:
            raise ValueError("Restore source is not a valid AI Dev Company database backup")
    finally:
        check_conn.close()
    destination.parent.mkdir(parents=True, exist_ok=True)
    src, dst = sqlite3.connect(backup_path), sqlite3.connect(destination)
    try:
        src.backup(dst)
        check = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError(f"Restored database integrity check failed: {check}")
    finally:
        dst.close()
        src.close()
    return destination
```
