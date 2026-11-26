---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/security.py"
lang: "python"
size: 829
lines: 22
mtime: "2026-10-26T10:24:48.000Z"
sha256: 496b262eadaee061
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/security.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/security.py`

```python
from pathlib import Path
import shlex

class SecurityError(RuntimeError):
    pass

def ensure_within_workspace(path: Path, workspace: Path) -> Path:
    resolved, root = path.resolve(), workspace.resolve()
    if resolved != root and root not in resolved.parents:
        raise SecurityError(f"Path escapes workspace: {resolved}")
    return resolved

def validate_command(command: str, allowed_commands: tuple[str, ...]) -> list[str]:
    parts = shlex.split(command)
    if not parts:
        raise SecurityError("Empty command")
    if Path(parts[0]).name not in allowed_commands:
        raise SecurityError(f"Command '{Path(parts[0]).name}' is not allowed")
    if any(token in command for token in (";", "&&", "||", "|", ">", "<", "`", "$(")):
        raise SecurityError("Shell operators are forbidden")
    return parts
```
