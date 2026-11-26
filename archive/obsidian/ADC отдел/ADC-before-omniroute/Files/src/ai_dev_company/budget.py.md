---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/budget.py"
lang: "python"
size: 10635
lines: 177
mtime: "2026-10-26T14:53:24.000Z"
sha256: f9b91044a222a3fe
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/budget.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/budget.py`

```python
from dataclasses import dataclass
from datetime import datetime, timezone
import math
import uuid


@dataclass(frozen=True)
class BudgetStatus:
    spent_usd: float
    budget_usd: float
    percent: float
    can_start_new_task: bool
    warning: bool
    daily_spent_usd: float = 0.0
    daily_budget_usd: float = 5.0
    reserved_usd: float = 0.0
    daily_reserved_usd: float = 0.0
    daily_percent: float = 0.0


class BudgetExceeded(RuntimeError):
    pass


class BudgetController:
    def __init__(self, db, budget_usd: float, warn_percent: int = 70,
                 pause_percent: int = 90, daily_budget_usd: float = 5.0):
        if (not math.isfinite(float(budget_usd)) or not math.isfinite(float(daily_budget_usd)) or
                budget_usd <= 0 or daily_budget_usd <= 0):
            raise ValueError("Budgets must be positive")
        if not 0 < warn_percent <= 100 or not 0 < pause_percent <= 100:
            raise ValueError("Budget percentages must be in (0, 100]")
        if warn_percent > pause_percent:
            raise ValueError("Warning threshold cannot exceed pause threshold")
        self.db, self.budget_usd = db, float(budget_usd)
        self.daily_budget_usd = float(daily_budget_usd)
        self.warn_percent, self.pause_percent = warn_percent, pause_percent

    @staticmethod
    def _periods():
        now = datetime.now(timezone.utc)
        return now.strftime("%Y-%m"), now.strftime("%Y-%m-%d")

    def status(self) -> BudgetStatus:
        month, day = self._periods()
        with self.db.connect() as conn:
            rows = conn.execute("""
                SELECT COALESCE(SUM(CASE WHEN substr(created_at,1,7)=? THEN amount_usd ELSE 0 END),0) monthly,
                       COALESCE(SUM(CASE WHEN substr(created_at,1,10)=? THEN amount_usd ELSE 0 END),0) daily
                FROM spend
            """, (month, day)).fetchone()
            reservations = conn.execute("""
                SELECT COALESCE(SUM(CASE WHEN substr(created_at,1,7)=? THEN reserved_usd ELSE 0 END),0) monthly,
                       COALESCE(SUM(CASE WHEN substr(created_at,1,10)=? THEN reserved_usd ELSE 0 END),0) daily
                FROM budget_reservations WHERE status IN ('pending','unknown')
            """, (month, day)).fetchone()
        spent = float(rows["monthly"])
        daily_spent = float(rows["daily"])
        reserved = float(reservations["monthly"])
        daily_reserved = float(reservations["daily"])
        pct = (spent + reserved) / self.budget_usd * 100
        daily_pct = (daily_spent + daily_reserved) / self.daily_budget_usd * 100
        can_start = (pct < self.pause_percent and daily_pct < self.pause_percent)
        return BudgetStatus(spent, self.budget_usd, pct, can_start,
                            pct >= self.warn_percent or daily_pct >= self.warn_percent,
                            daily_spent, self.daily_budget_usd, reserved, daily_reserved, daily_pct)

    def record(self, project_id, amount_usd: float, provider: str, purpose: str):
        if not math.isfinite(float(amount_usd)) or amount_usd < 0:
            raise ValueError("Spend cannot be negative")
        with self.db.connect() as conn:
            conn.execute("INSERT INTO spend(project_id,amount_usd,provider,purpose) VALUES(?,?,?,?)",
                         (project_id, amount_usd, provider, purpose))

    def reserve(self, project_id: str | None, estimate_usd: float, provider: str,
                purpose: str) -> str:
        if not math.isfinite(float(estimate_usd)) or estimate_usd < 0:
            raise ValueError("Reservation cannot be negative")
        reservation_id = uuid.uuid4().hex
        month, day = self._periods()
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            spent = conn.execute("""
                SELECT COALESCE(SUM(CASE WHEN substr(created_at,1,7)=? THEN amount_usd ELSE 0 END),0) monthly,
                       COALESCE(SUM(CASE WHEN substr(created_at,1,10)=? THEN amount_usd ELSE 0 END),0) daily
                FROM spend
            """, (month, day)).fetchone()
            reserved = conn.execute("""
                SELECT COALESCE(SUM(CASE WHEN substr(created_at,1,7)=? THEN reserved_usd ELSE 0 END),0) monthly,
                       COALESCE(SUM(CASE WHEN substr(created_at,1,10)=? THEN reserved_usd ELSE 0 END),0) daily
                FROM budget_reservations WHERE status IN ('pending','unknown')
            """, (month, day)).fetchone()
            # Stop at the threshold itself, matching status().can_start_new_task.
            if float(spent["monthly"]) + float(reserved["monthly"]) + estimate_usd >= self.budget_usd * self.pause_percent / 100:
                raise BudgetExceeded("Request estimate would reach or cross the configured monthly pause threshold")
            if float(spent["daily"]) + float(reserved["daily"]) + estimate_usd >= self.daily_budget_usd * self.pause_percent / 100:
                raise BudgetExceeded("Request estimate would reach or cross the configured daily budget pause threshold")
            conn.execute("INSERT INTO budget_reservations(id,project_id,reserved_usd,status,provider,purpose) VALUES(?,?,?,'pending',?,?)",
                         (reservation_id, project_id, estimate_usd, provider, purpose))
        if project_id:
            self.db.event(project_id, "info", "budget_reserved", "Budget reserved before model call",
                          {"reservation_id": reservation_id, "reserved_usd": estimate_usd, "provider": provider})
        return reservation_id

    def settle(self, reservation_id: str, actual_usd: float, purpose: str,
               actual_source: str = "provider_reported"):
        if not math.isfinite(float(actual_usd)) or actual_usd < 0:
            raise ValueError("Actual cost cannot be negative")
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM budget_reservations WHERE id=?", (reservation_id,)).fetchone()
            if not row or row["status"] != "pending":
                raise ValueError("Pending reservation not found")
            conn.execute("INSERT INTO spend(project_id,amount_usd,provider,purpose) VALUES(?,?,?,?)",
                         (row["project_id"], actual_usd, row["provider"], f"{purpose}; billing={actual_source}"))
            conn.execute("UPDATE budget_reservations SET actual_usd=?,status='settled',settled_at=CURRENT_TIMESTAMP WHERE id=?",
                         (actual_usd, reservation_id))
        if row["project_id"]:
            event_level = "warning" if actual_usd > float(row["reserved_usd"]) else "info"
            self.db.event(row["project_id"], event_level, "budget_settled", "Model usage cost recorded",
                          {"reservation_id": reservation_id, "actual_usd": actual_usd,
                           "reserved_usd": float(row["reserved_usd"]), "exceeded_reservation": actual_usd > float(row["reserved_usd"]),
                           "source": actual_source})

    def reconcile_unknown(self, reservation_id: str, actual_usd: float, *, by: str, reason: str) -> dict:
        """Resolve an unknown reservation after a human checks provider billing records."""
        if not math.isfinite(float(actual_usd)) or actual_usd < 0:
            raise ValueError("Reconciled spend must be finite and non-negative")
        operator, detail = str(by).strip(), str(reason).strip()
        if not operator or not detail:
            raise ValueError("Operator and billing-reconciliation reason are required")
        with self.db.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT * FROM budget_reservations WHERE id=? AND status='unknown'",
                               (reservation_id,)).fetchone()
            if not row:
                raise ValueError("Unknown budget reservation not found")
            conn.execute("INSERT INTO spend(project_id,amount_usd,provider,purpose) VALUES(?,?,?,?)",
                         (row["project_id"], float(actual_usd), row["provider"],
                          f"Reconciled from unknown reservation {reservation_id}; operator={operator}; reason={detail}"))
            conn.execute("UPDATE budget_reservations SET actual_usd=?,status='settled',settled_at=CURRENT_TIMESTAMP WHERE id=? AND status='unknown'",
                         (float(actual_usd), reservation_id))
            result = {"reservation_id": reservation_id, "project_id": row["project_id"],
                      "reserved_usd": float(row["reserved_usd"]), "actual_usd": float(actual_usd),
                      "verified_by_operator": operator, "reason": detail,
                      "note": "Human attestation only; verify the amount against the provider's billing records."}
        if row["project_id"]:
            self.db.event(row["project_id"], "warning", "budget_reservation_reconciled",
                          "Unknown reservation reconciled after human billing review", result)
        return result

    def reservations(self, *, status: str = "unknown", limit: int = 100) -> list[dict]:
        if status not in {"pending", "unknown", "all"}:
            raise ValueError("status must be pending, unknown or all")
        cap = max(1, min(int(limit), 500))
        query = "SELECT id,project_id,reserved_usd,actual_usd,status,provider,purpose,created_at,settled_at FROM budget_reservations"
        params: list[object] = []
        if status != "all":
            query += " WHERE status=?"
            params.append(status)
        query += " ORDER BY created_at DESC LIMIT ?"
        params.append(cap)
        with self.db.connect() as conn:
            rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def release(self, reservation_id: str, *, unknown: bool = False, reason: str = ""):
        status = "unknown" if unknown else "failed"
        with self.db.connect() as conn:
            row = conn.execute("SELECT project_id FROM budget_reservations WHERE id=? AND status='pending'", (reservation_id,)).fetchone()
            if not row:
                return
            conn.execute("UPDATE budget_reservations SET status=?,settled_at=CURRENT_TIMESTAMP WHERE id=?", (status, reservation_id))
        if row["project_id"]:
            self.db.event(row["project_id"], "warning", "budget_reservation_released" if not unknown else "budget_reservation_unknown",
                          "Reservation failed" if not unknown else "Request outcome unknown; conservative budget hold retained",
                          {"reservation_id": reservation_id, "reason": reason})
```
