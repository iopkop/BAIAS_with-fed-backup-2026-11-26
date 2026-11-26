---
project: "ADC-current"
file: "src/ai_dev_company/omniroute_free.py"
lang: "python"
size: 847
lines: 23
mtime: "2026-10-29T21:45:25.555Z"
sha256: 7f3d841783e19952
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# src/ai_dev_company/omniroute_free.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `src/ai_dev_company/omniroute_free.py`

```python
"""Allowlisted OmniRoute profile aliases that remain inside strict free routing."""

OMNIROUTE_FREE_PROFILES = (
    {
        "id": "auto/fast",
        "name": "OmniRoute auto/fast — routine tasks",
        "task_fit": "Small, straightforward changes and short reviews; latency-first.",
    },
    {
        "id": "auto/coding",
        "name": "OmniRoute auto/coding — implementation",
        "task_fit": "Typical coding, bug fixes, tests, and tool-using work.",
    },
    {
        "id": "auto/smart",
        "name": "OmniRoute auto/smart — complex work",
        "task_fit": "Architecture, difficult debugging, security analysis, and multi-step reasoning.",
    },
)
OMNIROUTE_FREE_MODEL_IDS = frozenset(profile["id"] for profile in OMNIROUTE_FREE_PROFILES)
OMNIROUTE_DEFAULT_MODEL = "auto/coding"
OMNIROUTE_CEO_MODEL = "auto/smart"
```
