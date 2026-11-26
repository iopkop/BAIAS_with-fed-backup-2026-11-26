---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/config.py"
lang: "python"
size: 1661
lines: 36
mtime: "2026-10-26T10:24:48.000Z"
sha256: dbed89127ffc0c7d
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/config.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/config.py`

```python
from dataclasses import dataclass
from pathlib import Path
import os

def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    return default if value is None else value.strip().lower() in {"1", "true", "yes", "on"}

@dataclass(frozen=True)
class Settings:
    data_dir: Path
    workspace_dir: Path
    monthly_budget_usd: float = 100.0
    budget_warn_percent: int = 70
    budget_pause_percent: int = 90
    opencode_enabled: bool = False
    opencode_command: str = "opencode"
    opencode_timeout_seconds: int = 900
    require_approval_for_external_actions: bool = True
    allowed_commands: tuple[str, ...] = ("pytest", "python", "git")

    @classmethod
    def from_env(cls):
        return cls(
            data_dir=Path(os.getenv("ADC_DATA_DIR", "./.adc-data")).expanduser().resolve(),
            workspace_dir=Path(os.getenv("ADC_WORKSPACE_DIR", "./workspace")).expanduser().resolve(),
            monthly_budget_usd=float(os.getenv("ADC_MONTHLY_BUDGET_USD", "100")),
            budget_warn_percent=int(os.getenv("ADC_BUDGET_WARN_PERCENT", "70")),
            budget_pause_percent=int(os.getenv("ADC_BUDGET_PAUSE_PERCENT", "90")),
            opencode_enabled=_bool("ADC_OPENCODE_ENABLED", False),
            opencode_command=os.getenv("ADC_OPENCODE_COMMAND", "opencode"),
            opencode_timeout_seconds=int(os.getenv("ADC_OPENCODE_TIMEOUT_SECONDS", "900")),
            require_approval_for_external_actions=_bool("ADC_REQUIRE_APPROVAL_FOR_EXTERNAL_ACTIONS", True),
            allowed_commands=tuple(x.strip() for x in os.getenv("ADC_ALLOWED_COMMANDS", "pytest,python,git").split(",") if x.strip()),
        )
```
