---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/db.py"
lang: "python"
size: 6360
lines: 119
mtime: "2026-10-29T20:50:33.000Z"
sha256: 0e4ae1aa41f04ebe
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/db.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/db.py`

```python
import json
import sqlite3
from pathlib import Path
from contextlib import contextmanager

SCHEMA = '''
CREATE TABLE IF NOT EXISTS projects (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, workspace TEXT NOT NULL,
 spec_path TEXT, status TEXT NOT NULL DEFAULT 'created',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS tasks (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL, title TEXT NOT NULL,
 description TEXT NOT NULL, role TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'planned',
 risk TEXT NOT NULL DEFAULT 'low', created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 depends_on_json TEXT NOT NULL DEFAULT '[]', acceptance_criteria_json TEXT NOT NULL DEFAULT '[]',
 plan_source TEXT NOT NULL DEFAULT 'rules', model_id TEXT, model_reason TEXT NOT NULL DEFAULT '',
 FOREIGN KEY(project_id) REFERENCES projects(id)
);
CREATE TABLE IF NOT EXISTS approvals (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL, task_id TEXT,
 action TEXT NOT NULL, reason TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
 requested_by TEXT NOT NULL DEFAULT 'system', decided_by TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, decided_at TEXT,
 FOREIGN KEY(project_id) REFERENCES projects(id)
);
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT, level TEXT NOT NULL,
 event_type TEXT NOT NULL, message TEXT NOT NULL, details_json TEXT NOT NULL DEFAULT '{}',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS spend (
 id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT, amount_usd REAL NOT NULL,
 provider TEXT NOT NULL, purpose TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS leads (
 id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL,
 company_name TEXT NOT NULL, company_name_norm TEXT NOT NULL, domain TEXT,
 domain_norm TEXT, country TEXT, company_type TEXT, description TEXT,
 contact_email TEXT, status TEXT NOT NULL DEFAULT 'new', qualification TEXT NOT NULL DEFAULT 'unknown', score INTEGER NOT NULL DEFAULT 0,
 score_reasons_json TEXT NOT NULL DEFAULT '[]', confidence TEXT NOT NULL DEFAULT 'low',
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project_id) REFERENCES projects(id),
 UNIQUE(project_id, company_name_norm)
);
CREATE INDEX IF NOT EXISTS idx_leads_project_score ON leads(project_id, score DESC);
CREATE INDEX IF NOT EXISTS idx_leads_project_domain ON leads(project_id, domain_norm);
CREATE TABLE IF NOT EXISTS lead_sources (
 id INTEGER PRIMARY KEY AUTOINCREMENT, lead_id INTEGER NOT NULL,
 source_name TEXT NOT NULL, source_url TEXT NOT NULL, source_date TEXT,
 collected_at TEXT NOT NULL, import_batch_id TEXT,
 FOREIGN KEY(lead_id) REFERENCES leads(id) ON DELETE CASCADE,
 UNIQUE(lead_id, source_name, source_url, source_date)
);
CREATE TABLE IF NOT EXISTS message_drafts (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL, lead_id INTEGER NOT NULL,
 channel TEXT NOT NULL DEFAULT 'manual', recipient TEXT, subject TEXT, body TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'pending_review', approved_by TEXT, approved_at TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project_id) REFERENCES projects(id), FOREIGN KEY(lead_id) REFERENCES leads(id)
);
CREATE INDEX IF NOT EXISTS idx_drafts_project_status ON message_drafts(project_id, status);
CREATE TABLE IF NOT EXISTS agent_runs (
 id TEXT PRIMARY KEY, project_id TEXT NOT NULL, task_id TEXT, role TEXT NOT NULL,
 model TEXT, status TEXT NOT NULL, input_tokens INTEGER, output_tokens INTEGER,
 cost_usd REAL, duration_ms INTEGER, error TEXT, review_text TEXT,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project_id) REFERENCES projects(id)
);
CREATE TABLE IF NOT EXISTS budget_reservations (
 id TEXT PRIMARY KEY, project_id TEXT, reserved_usd REAL NOT NULL,
 actual_usd REAL, status TEXT NOT NULL DEFAULT 'pending', provider TEXT NOT NULL,
 purpose TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 settled_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_events_project_created ON events(project_id, created_at);
'''

class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as conn:
            conn.executescript(SCHEMA)
            # Lightweight forward-compatible migration for databases created by earlier MVPs.
            task_columns = {row[1] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
            for name, definition in (("depends_on_json", "TEXT NOT NULL DEFAULT '[]'"), ("acceptance_criteria_json", "TEXT NOT NULL DEFAULT '[]'"), ("plan_source", "TEXT NOT NULL DEFAULT 'rules'"), ("model_id", "TEXT"), ("model_reason", "TEXT NOT NULL DEFAULT ''")):
                if name not in task_columns:
                    conn.execute(f"ALTER TABLE tasks ADD COLUMN {name} {definition}")
            lead_columns = {row[1] for row in conn.execute("PRAGMA table_info(leads)").fetchall()}
            if "qualification" not in lead_columns:
                conn.execute("ALTER TABLE leads ADD COLUMN qualification TEXT NOT NULL DEFAULT 'unknown'")
            run_columns = {row[1] for row in conn.execute("PRAGMA table_info(agent_runs)").fetchall()}
            if "review_text" not in run_columns:
                conn.execute("ALTER TABLE agent_runs ADD COLUMN review_text TEXT")

    @contextmanager
    def connect(self):
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def event(self, project_id, level, event_type, message, details=None):
        safe_details = json.dumps(details or {}, ensure_ascii=False, default=str)
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO events(project_id,level,event_type,message,details_json) VALUES(?,?,?,?,?)",
                (project_id, level, event_type, message, safe_details),
            )
```
