"""Substitute for coverage.py (not installed): import every src module and report import/reference coverage of tests."""
import importlib, sys, traceback
from pathlib import Path
root = Path(sys.argv[1]).resolve()
src = root / "src"
sys.path.insert(0, str(src))
mods = sorted(p.stem for p in (src / "ai_dev_company").glob("*.py") if p.stem != "__init__")
imported, failed = [], []
for m in mods:
    try:
        importlib.import_module("ai_dev_company." + m)
        imported.append(m)
    except Exception as exc:
        failed.append((m, f"{type(exc).__name__}: {exc}"))
print(f"modules total={len(mods)} imported={len(imported)} failed={len(failed)}")
for m, e in failed:
    print(f"FAIL {m}: {e}")
print("imported:", ", ".join(imported))
