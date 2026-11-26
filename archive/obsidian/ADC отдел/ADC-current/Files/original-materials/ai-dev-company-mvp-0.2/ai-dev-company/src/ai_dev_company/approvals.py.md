---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/approvals.py"
lang: "python"
size: 1195
lines: 20
mtime: "2026-10-26T10:24:48.000Z"
sha256: fb2d14e3afde50aa
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/approvals.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/approvals.py`

```python
import uuid

def request_approval(db, project_id: str, action: str, reason: str, task_id=None, requested_by="system") -> str:
    approval_id = uuid.uuid4().hex[:10]
    with db.connect() as conn:
        conn.execute("INSERT INTO approvals(id,project_id,task_id,action,reason,requested_by) VALUES(?,?,?,?,?,?)",
                     (approval_id, project_id, task_id, action, reason, requested_by))
    db.event(project_id, "warning", "approval_requested", f"Approval requested: {action}",
             {"approval_id": approval_id, "reason": reason})
    return approval_id

def decide_approval(db, project_id: str, approval_id: str, approve: bool, decided_by: str):
    status = "approved" if approve else "rejected"
    with db.connect() as conn:
        cur = conn.execute("UPDATE approvals SET status=?,decided_by=?,decided_at=CURRENT_TIMESTAMP WHERE id=? AND project_id=? AND status='pending'",
                           (status, decided_by, approval_id, project_id))
        if cur.rowcount != 1:
            raise ValueError("Pending approval not found")
    db.event(project_id, "info", "approval_decided", f"Approval {status}", {"approval_id": approval_id, "decided_by": decided_by})
```
