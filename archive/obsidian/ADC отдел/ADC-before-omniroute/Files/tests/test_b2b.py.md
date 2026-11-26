---
project: "ADC-before-omniroute"
file: "tests/test_b2b.py"
lang: "python"
size: 7793
lines: 168
mtime: "2026-10-29T20:47:28.000Z"
sha256: ab92224270d6ed0a
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_b2b.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_b2b.py`

```python
import csv
import json

import pytest

from ai_dev_company.db import Database
from ai_dev_company.service import CompanyService
from ai_dev_company.leads import ICP, LeadImportError, LeadService, classify_reply, normalize_domain


def setup_project(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    service = CompanyService(db, tmp_path / "workspace")
    project = service.init_project("b2b-finder")
    return db, project, LeadService(db)


def make_csv(path, rows):
    fields = ["company_name", "domain", "country", "company_type", "description", "contact_email",
              "source_name", "source_url", "source_date"]
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def sample_row(**overrides):
    row = {"company_name": "Acme Industrial Ltd", "domain": "https://www.acme.example/",
           "country": "Sweden", "company_type": "distributor",
           "description": "Industrial sensors and automation equipment distributor",
           "contact_email": "purchasing@acme.example", "source_name": "Approved catalog",
           "source_url": "https://catalog.example/company/acme", "source_date": "2026-10-20"}
    row.update(overrides)
    return row


def sample_icp():
    return ICP.from_dict({"product_keywords": ["industrial sensors"], "positive_keywords": ["distributor"],
                          "target_countries": ["Sweden"], "target_company_types": ["distributor"],
                          "excluded_keywords": ["sanctioned"], "minimum_score": 50})


def test_csv_import_deduplicates_by_domain_and_does_not_duplicate_source(tmp_path):
    db, project, leads = setup_project(tmp_path)
    path = tmp_path / "leads.csv"
    make_csv(path, [sample_row()])
    first = leads.import_csv(project, path, sample_icp())
    second = leads.import_csv(project, path, sample_icp())
    assert first["added"] == 1
    assert first["sources_added"] == 1
    assert second["added"] == 0
    assert second["duplicates"] == 1
    assert second["sources_added"] == 0
    items = leads.list_leads(project)
    assert len(items) == 1
    assert items[0]["qualification"] == "qualified"
    assert items[0]["score"] >= 50
    assert any("Итог" in reason for reason in items[0]["score_reasons"])
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM lead_sources").fetchone()[0] == 1


def test_duplicate_domain_from_second_source_adds_provenance_without_new_lead(tmp_path):
    _, project, leads = setup_project(tmp_path)
    path = tmp_path / "leads.csv"
    make_csv(path, [sample_row()])
    leads.import_csv(project, path, sample_icp())
    make_csv(path, [sample_row(company_name="Acme AB", source_name="Official site",
                              source_url="https://acme.example/about", source_date="2026-10-22")])
    result = leads.import_csv(project, path, sample_icp())
    assert result["added"] == 0 and result["duplicates"] == 1 and result["sources_added"] == 1
    assert len(leads.list_leads(project)) == 1
    assert leads.list_leads(project)[0]["source_count"] == 2


def test_import_rejects_missing_provenance_url(tmp_path):
    _, project, leads = setup_project(tmp_path)
    path = tmp_path / "leads.csv"
    make_csv(path, [sample_row(source_url="file:///etc/passwd")])
    with pytest.raises(LeadImportError, match=r"verifiable http\(s\)"):
        leads.import_csv(project, path, sample_icp())



def test_import_requires_an_explicit_source_date(tmp_path):
    _, project, leads = setup_project(tmp_path)
    path = tmp_path / "leads.csv"
    make_csv(path, [sample_row(source_date="")])
    with pytest.raises(LeadImportError, match="source_date is required"):
        leads.import_csv(project, path, sample_icp())

def test_excluded_lead_is_scored_as_excluded(tmp_path):
    _, project, leads = setup_project(tmp_path)
    path = tmp_path / "leads.csv"
    make_csv(path, [sample_row(description="sanctioned industrial sensors distributor")])
    leads.import_csv(project, path, sample_icp())
    lead = leads.list_leads(project)[0]
    assert lead["qualification"] == "excluded"
    assert lead["score"] == 0
    assert lead["status"] == "excluded"
    with pytest.raises(ValueError, match="ICP-qualified"):
        leads.create_draft(project, lead["id"], "industrial sensors")


def test_draft_requires_qualified_lead_and_approval_never_sends(tmp_path):
    db, project, leads = setup_project(tmp_path)
    path = tmp_path / "leads.csv"
    make_csv(path, [sample_row()])
    leads.import_csv(project, path, sample_icp())
    lead = leads.list_leads(project)[0]
    leads.set_lead_status(project, lead["id"], "verified", "manager")
    leads.set_lead_status(project, lead["id"], "qualified", "manager")
    draft = leads.create_draft(project, lead["id"], "industrial sensors", language="en")
    assert draft["sent"] is False
    assert draft["status"] == "pending_review"
    assert "Acme Industrial Ltd" in draft["body"]
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM message_drafts WHERE id=?", (draft["id"],)).fetchone()[0] == "pending_review"
    leads.approve_draft(project, draft["id"], "test-manager")
    with db.connect() as conn:
        row = conn.execute("SELECT status,approved_by FROM message_drafts WHERE id=?", (draft["id"],)).fetchone()
        assert row["status"] == "approved"
        assert row["approved_by"] == "test-manager"
        assert conn.execute("SELECT status FROM leads WHERE id=?", (lead["id"],)).fetchone()[0] == "approved"
        # There is intentionally no send/outbox API in the MVP.
        assert conn.execute("SELECT COUNT(*) FROM events WHERE event_type='message_sent'").fetchone()[0] == 0


def test_reimport_that_changes_qualification_blocks_old_draft_approval(tmp_path):
    _, project, leads = setup_project(tmp_path)
    path = tmp_path / "leads.csv"
    make_csv(path, [sample_row()])
    leads.import_csv(project, path, sample_icp())
    lead = leads.list_leads(project)[0]
    leads.set_lead_status(project, lead["id"], "verified", "manager")
    leads.set_lead_status(project, lead["id"], "qualified", "manager")
    draft = leads.create_draft(project, lead["id"], "industrial sensors")
    leads.import_csv(project, path, ICP.from_dict({"product_keywords": ["industrial sensors"],
        "positive_keywords": ["distributor"], "target_countries": ["Sweden"],
        "target_company_types": ["distributor"], "excluded_keywords": ["Acme"], "minimum_score": 50}))
    with pytest.raises(ValueError, match="no longer eligible"):
        leads.approve_draft(project, draft["id"], "manager")


def test_reply_classification_prioritizes_opt_out_and_never_automates(tmp_path):
    result = classify_reply("I am interested, but unsubscribe me please")
    assert result["classification"] == "opt_out"
    assert result["requires_human_review"] is True
    assert result["method"] == "keyword_heuristic"


def test_domain_normalization():
    assert normalize_domain("HTTPS://WWW.Example.com/path") == "example.com"
    assert normalize_domain("someone@example.com") is None


def test_lead_status_transition_requires_human_and_approved_draft(tmp_path):
    _, project, leads = setup_project(tmp_path)
    path = tmp_path / "leads.csv"
    make_csv(path, [sample_row()])
    leads.import_csv(project, path, sample_icp())
    lead = leads.list_leads(project)[0]
    leads.set_lead_status(project, lead["id"], "verified", "manager")
    leads.set_lead_status(project, lead["id"], "qualified", "manager")
    draft = leads.create_draft(project, lead["id"], "industrial sensors")
    with pytest.raises(ValueError, match="human approval"):
        leads.set_lead_status(project, lead["id"], "approved", "manager")
```
