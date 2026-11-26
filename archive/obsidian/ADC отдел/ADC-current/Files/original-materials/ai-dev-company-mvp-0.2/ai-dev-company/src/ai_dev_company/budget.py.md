---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/budget.py"
lang: "python"
size: 1405
lines: 33
mtime: "2026-10-26T10:24:48.000Z"
sha256: ab24dbe8ab2788ab
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/budget.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/budget.py`

```python
from dataclasses import dataclass
from datetime import datetime, timezone

@dataclass(frozen=True)
class BudgetStatus:
    spent_usd: float
    budget_usd: float
    percent: float
    can_start_new_task: bool
    warning: bool

class BudgetController:
    def __init__(self, db, budget_usd: float, warn_percent: int = 70, pause_percent: int = 90):
        if budget_usd <= 0:
            raise ValueError("Budget must be positive")
        self.db, self.budget_usd = db, budget_usd
        self.warn_percent, self.pause_percent = warn_percent, pause_percent

    def status(self) -> BudgetStatus:
        month = datetime.now(timezone.utc).strftime("%Y-%m")
        with self.db.connect() as conn:
            row = conn.execute("SELECT COALESCE(SUM(amount_usd),0) total FROM spend WHERE substr(created_at,1,7)=?", (month,)).fetchone()
        spent = float(row["total"])
        pct = spent / self.budget_usd * 100
        return BudgetStatus(spent, self.budget_usd, pct, pct < self.pause_percent, pct >= self.warn_percent)

    def record(self, project_id, amount_usd: float, provider: str, purpose: str):
        if amount_usd < 0:
            raise ValueError("Spend cannot be negative")
        with self.db.connect() as conn:
            conn.execute("INSERT INTO spend(project_id,amount_usd,provider,purpose) VALUES(?,?,?,?)",
                         (project_id, amount_usd, provider, purpose))
```
