---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/leads.py"
lang: "python"
size: 26807
lines: 404
mtime: "2026-10-26T10:20:28.000Z"
sha256: 496c26932a536608
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/leads.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/leads.py`

```python
"""Auditable B2B lead import, deduplication, scoring, drafts, and reporting.

The only v0.3 discovery source is a manually supplied CSV exported from an
approved API/catalog or curated by a human. There is no web scraping or sender.
"""
from __future__ import annotations

import csv
import json
import re
import uuid
import unicodedata
from dataclasses import dataclass
from datetime import date
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse


class LeadImportError(ValueError):
    pass


def normalize_company_name(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold().strip()
    value = re.sub(r"\b(incorporated|inc\.?|llc|ltd\.?|limited|gmbh|corp\.?|corporation|co\.?|company|ооо|ао|пао)\b", " ", value)
    # `\w` is Unicode-aware: Chinese, Arabic, accents and other alphabets remain deduplicable.
    return re.sub(r"[\W_]+", " ", value, flags=re.UNICODE).strip()


def normalize_domain(value: str | None) -> str | None:
    value = (value or "").strip().lower()
    if not value:
        return None
    if "@" in value and "://" not in value:
        return None
    parsed = urlparse(value if "://" in value else "https://" + value)
    host = (parsed.hostname or "").rstrip(".").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host or "." not in host or any(ch.isspace() for ch in host):
        return None
    try:
        host = host.encode("idna").decode("ascii")
    except UnicodeError:
        return None
    return host


def _valid_source_url(value: str) -> bool:
    try:
        p = urlparse(value.strip())
        return p.scheme in {"http", "https"} and bool(p.netloc) and not any(c.isspace() for c in value)
    except Exception:
        return False


@dataclass(frozen=True)
class ICP:
    product_keywords: tuple[str, ...] = ()
    positive_keywords: tuple[str, ...] = ()
    target_countries: tuple[str, ...] = ()
    target_company_types: tuple[str, ...] = ()
    excluded_keywords: tuple[str, ...] = ()
    minimum_score: int = 50

    @classmethod
    def from_dict(cls, raw: dict) -> "ICP":
        if not isinstance(raw, dict):
            raise ValueError("ICP JSON must be an object")
        def items(key):
            value = raw.get(key, [])
            if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
                raise ValueError(f"ICP field {key!r} must be an array of strings")
            return tuple(x.strip() for x in value if x.strip())
        minimum = int(raw.get("minimum_score", 50))
        if not 0 <= minimum <= 100:
            raise ValueError("ICP minimum_score must be between 0 and 100")
        return cls(items("product_keywords"), items("positive_keywords"), items("target_countries"),
                   items("target_company_types"), items("excluded_keywords"), minimum)

    @classmethod
    def from_file(cls, path: Path) -> "ICP":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


def score_company(name: str, country: str | None, company_type: str | None,
                  description: str | None, domain: str | None, icp: ICP) -> tuple[int, list[str], str, str]:
    evidence = " ".join(x or "" for x in (name, country, company_type, description)).casefold()
    reasons: list[str] = []
    excluded = [term for term in icp.excluded_keywords if term.casefold() in evidence]
    if excluded:
        reasons.append("Исключено по ICP: найдены стоп-слова — " + ", ".join(excluded))
        return 0, reasons, "high", "excluded"

    score = 0
    product = [term for term in icp.product_keywords if term.casefold() in evidence]
    if icp.product_keywords:
        points = round(40 * len(product) / len(icp.product_keywords))
        score += points
        reasons.append(f"Товары/категория: {len(product)} из {len(icp.product_keywords)} совпадений (+{points}/40)" if product
                       else "Товары/категория: совпадений в описании не найдено (+0/40)")
    positive = [term for term in icp.positive_keywords if term.casefold() in evidence]
    if icp.positive_keywords:
        points = round(25 * len(positive) / len(icp.positive_keywords))
        score += points
        reasons.append(f"Признаки клиента: {len(positive)} из {len(icp.positive_keywords)} (+{points}/25)")
    if icp.target_countries:
        match = next((c for c in icp.target_countries if country and c.casefold() == country.casefold()), None)
        points = 20 if match else 0
        score += points
        reasons.append(f"География совпала: {match} (+20/20)" if match else "География не подтверждена (+0/20)")
    if icp.target_company_types:
        match = next((t for t in icp.target_company_types if company_type and t.casefold() in company_type.casefold()), None)
        points = 15 if match else 0
        score += points
        reasons.append(f"Тип компании совпал: {match} (+15/15)" if match else "Тип компании не подтверждён (+0/15)")
    if domain:
        score += 5
        reasons.append("Указан домен компании (+5)")
    if description and description.strip():
        score += 5
        reasons.append("Есть описание компании (+5)")
    score = min(100, score)
    evidence_count = sum(bool(x and x.strip()) for x in (country, company_type, description, domain))
    confidence = "high" if evidence_count >= 4 else "medium" if evidence_count >= 2 else "low"
    status = "qualified" if score >= icp.minimum_score else "rejected"
    if not reasons:
        reasons.append("В ICP не настроены признаки; оценка неинформативна — настройте ICP перед использованием")
        status = "rejected"
    reasons.append(f"Итог: {score}/100; минимальный порог ICP: {icp.minimum_score}; уверенность: {confidence}")
    return score, reasons, confidence, status


class LeadService:
    def __init__(self, db):
        self.db = db

    def import_csv(self, project_id: str, csv_path: Path, icp: ICP) -> dict:
        csv_path = Path(csv_path)
        if not csv_path.is_file():
            raise FileNotFoundError(csv_path)
        batch_id = uuid.uuid4().hex[:12]
        added = duplicates = sources_added = 0
        collected_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with csv_path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if not reader.fieldnames:
                raise LeadImportError("CSV must have a header row")
            mapping = {name.strip().casefold(): name for name in reader.fieldnames if name}
            required = {"company_name", "source_name", "source_url", "source_date"}
            if not required.issubset(mapping):
                raise LeadImportError("CSV headers required: company_name, source_name, source_url, source_date; optional: domain, country, company_type, description, contact_email")
            rows = list(reader)
        with self.db.connect() as conn:
            project = conn.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone()
            if not project:
                raise ValueError(f"Project not found: {project_id}")
            for line_no, raw in enumerate(rows, start=2):
                row = {k: (raw.get(v) or "").strip() for k, v in mapping.items()}
                name = row.get("company_name", "")
                source_name, source_url = row.get("source_name", ""), row.get("source_url", "")
                if not name:
                    raise LeadImportError(f"Row {line_no}: company_name is required")
                if not source_name or not _valid_source_url(source_url):
                    raise LeadImportError(f"Row {line_no}: source_name and a verifiable http(s) source_url are required")
                source_date = row.get("source_date") or None
                if not source_date:
                    raise LeadImportError(f"Row {line_no}: source_date is required; use the source's publication/update date or the date a person verified the information")
                try:
                    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", source_date):
                        raise ValueError("date must use YYYY-MM-DD")
                    date.fromisoformat(source_date)
                except ValueError:
                    raise LeadImportError(f"Row {line_no}: source_date must be a valid YYYY-MM-DD date") from None
                domain = row.get("domain") or None
                normalized_domain = normalize_domain(domain)
                name_norm = normalize_company_name(name)
                if not name_norm:
                    raise LeadImportError(f"Row {line_no}: company_name contains no usable characters")
                existing = None
                if normalized_domain:
                    existing = conn.execute("SELECT * FROM leads WHERE project_id=? AND domain_norm=? LIMIT 1",
                                            (project_id, normalized_domain)).fetchone()
                if existing is None:
                    existing = conn.execute("SELECT * FROM leads WHERE project_id=? AND company_name_norm=? LIMIT 1",
                                            (project_id, name_norm)).fetchone()
                country = row.get("country") or None
                company_type = row.get("company_type") or None
                description = row.get("description") or None
                email = row.get("contact_email") or None
                if existing:
                    lead_id = existing["id"]
                    duplicates += 1
                    # Enrich only missing fields; do not overwrite an existing asserted fact.
                    merged = {
                        "domain": existing["domain"] or domain,
                        "country": existing["country"] or country,
                        "company_type": existing["company_type"] or company_type,
                        "description": existing["description"] or description,
                        "contact_email": existing["contact_email"] or email,
                    }
                    score, reasons, confidence, status = score_company(existing["company_name"], merged["country"],
                        merged["company_type"], merged["description"], merged["domain"], icp)
                    # If refreshed ICP/source data excludes the lead, immediately close outreach stages.
                    next_pipeline_status = existing["status"]
                    if status in {"excluded", "rejected"} and existing["status"] in {"new", "verified", "qualified", "draft", "approved"}:
                        next_pipeline_status = status
                    conn.execute("""UPDATE leads SET domain=?,domain_norm=?,country=?,company_type=?,description=?,contact_email=?,
                                      score=?,score_reasons_json=?,confidence=?,qualification=?,status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                                 (merged["domain"], normalize_domain(merged["domain"]), merged["country"], merged["company_type"],
                                  merged["description"], merged["contact_email"], score, json.dumps(reasons, ensure_ascii=False),
                                  confidence, status, next_pipeline_status, lead_id))
                else:
                    score, reasons, confidence, status = score_company(name, country, company_type, description, domain, icp)
                    cur = conn.execute("""INSERT INTO leads(project_id,company_name,company_name_norm,domain,domain_norm,country,company_type,
                                      description,contact_email,status,qualification,score,score_reasons_json,confidence)
                                      VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (project_id, name, name_norm, domain, normalized_domain, country, company_type, description,
                         email, "new" if status == "qualified" else status, status, score,
                         json.dumps(reasons, ensure_ascii=False), confidence))
                    lead_id = cur.lastrowid
                    added += 1
                source_exists = conn.execute("""SELECT id FROM lead_sources WHERE lead_id=? AND source_name=? AND source_url=? AND source_date IS ? LIMIT 1""",
                                             (lead_id, source_name, source_url, source_date)).fetchone()
                if not source_exists:
                    conn.execute("INSERT INTO lead_sources(lead_id,source_name,source_url,source_date,collected_at,import_batch_id) VALUES(?,?,?,?,?,?)",
                                 (lead_id, source_name, source_url, source_date, collected_at, batch_id))
                    sources_added += 1
        self.db.event(project_id, "info", "leads_imported", "CSV lead import completed",
                      {"batch_id": batch_id, "added": added, "duplicates": duplicates, "sources_added": sources_added,
                       "rows": len(rows), "source": str(csv_path)})
        return {"batch_id": batch_id, "rows": len(rows), "added": added, "duplicates": duplicates, "sources_added": sources_added}

    def list_leads(self, project_id: str, limit: int = 100) -> list[dict]:
        limit = max(1, min(int(limit), 1000))
        with self.db.connect() as conn:
            rows = conn.execute("""SELECT l.*, (SELECT COUNT(*) FROM lead_sources s WHERE s.lead_id=l.id) source_count
                                    FROM leads l WHERE project_id=? ORDER BY score DESC, company_name LIMIT ?""",
                                (project_id, limit)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["score_reasons"] = json.loads(item.pop("score_reasons_json"))
            result.append(item)
        return result

    def export_csv(self, project_id: str, output_path: Path) -> int:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with self.db.connect() as conn:
            rows = conn.execute("""SELECT l.*, s.source_name, s.source_url, s.source_date, s.collected_at
                                    FROM leads l LEFT JOIN lead_sources s ON s.id=(SELECT MIN(s2.id) FROM lead_sources s2 WHERE s2.lead_id=l.id)
                                    WHERE l.project_id=? ORDER BY l.score DESC,l.company_name""", (project_id,)).fetchall()
        fields = ["company_name", "domain", "country", "company_type", "description", "contact_email", "score", "confidence", "status",
                  "score_reasons", "source_name", "source_url", "source_date", "collected_at"]
        with output_path.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                reasons = json.loads(row["score_reasons_json"])
                data = {key: row[key] if key in row.keys() else "" for key in fields}
                data["score_reasons"] = " | ".join(reasons)
                # Spreadsheet formula injection guard for any text column.
                for key, value in list(data.items()):
                    if isinstance(value, str) and value[:1] in {"=", "+", "-", "@", "\t", "\r"}:
                        data[key] = "'" + value
                writer.writerow(data)
        self.db.event(project_id, "info", "leads_exported", "Lead CSV exported", {"count": len(rows), "path": str(output_path)})
        return len(rows)

    def create_draft(self, project_id: str, lead_id: int, product_category: str,
                     language: str = "en", channel: str = "manual") -> dict:
        product_category = product_category.strip()
        if not product_category:
            raise ValueError("product_category is required and must reflect a user-provided product category")
        with self.db.connect() as conn:
            lead = conn.execute("SELECT * FROM leads WHERE project_id=? AND id=?", (project_id, lead_id)).fetchone()
            if not lead:
                raise ValueError("Lead not found in this project")
            if lead["qualification"] != "qualified" or lead["status"] not in {"qualified", "verified"}:
                raise ValueError("Drafts can only be created for ICP-qualified leads in qualified/verified status")
            if (language or "en").lower().startswith("ru"):
                subject = f"Вопрос о поставках: {product_category}"
                body = (f"Здравствуйте, команда {lead['company_name']}!\n\n"
                        f"Мы поставляем товары из Китая в категории «{product_category}» и хотели бы уточнить, "
                        "рассматриваете ли вы новых поставщиков по этой категории. Если это актуально, "
                        "могу направить краткую информацию для ознакомления.\n\n"
                        "Если вопрос не к вам, подскажите, пожалуйста, подходящий контакт. Если предложение неактуально, "
                        "сообщите об этом — повторно обращаться не будем.")
            else:
                subject = f"Supplier inquiry: {product_category}"
                body = (f"Hello {lead['company_name']} team,\n\n"
                        f"We supply products from China in the {product_category} category and would like to ask whether "
                        "you are open to considering suppliers in this category. If relevant, I can send a short overview "
                        "for your review.\n\n"
                        "If this is not the right contact, please point me to the appropriate person. If this is not relevant, "
                        "please let me know and I will not follow up.")
            draft_id = uuid.uuid4().hex[:12]
            conn.execute("INSERT INTO message_drafts(id,project_id,lead_id,channel,recipient,subject,body,status) VALUES(?,?,?,?,?,?,?,'pending_review')",
                         (draft_id, project_id, lead_id, channel, lead["contact_email"], subject, body))
            conn.execute("UPDATE leads SET status='draft',updated_at=CURRENT_TIMESTAMP WHERE id=?", (lead_id,))
        self.db.event(project_id, "warning", "draft_created", "Outbound message draft created; no message was sent",
                      {"draft_id": draft_id, "lead_id": lead_id, "channel": channel, "status": "pending_review"})
        return {"id": draft_id, "lead_id": lead_id, "recipient": lead["contact_email"], "subject": subject,
                "body": body, "status": "pending_review", "sent": False}

    def approve_draft(self, project_id: str, draft_id: str, approved_by: str) -> None:
        if not approved_by.strip():
            raise ValueError("approved_by is required")
        with self.db.connect() as conn:
            lead = conn.execute("SELECT l.qualification,l.status FROM message_drafts d JOIN leads l ON l.id=d.lead_id "
                                "WHERE d.id=? AND d.project_id=?", (draft_id, project_id)).fetchone()
            if not lead:
                raise ValueError("Draft not found in this project")
            if lead["qualification"] != "qualified" or lead["status"] in {"excluded", "refused", "rejected"}:
                raise ValueError("Cannot approve draft: lead is no longer eligible under the current ICP")
            cur = conn.execute("UPDATE message_drafts SET status='approved',approved_by=?,approved_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP "
                               "WHERE id=? AND project_id=? AND status='pending_review'", (approved_by, draft_id, project_id))
            if cur.rowcount != 1:
                raise ValueError("Pending draft not found; it may already be approved or belong to another project")
            conn.execute("UPDATE leads SET status='approved',updated_at=CURRENT_TIMESTAMP WHERE id=(SELECT lead_id FROM message_drafts WHERE id=?)", (draft_id,))
        self.db.event(project_id, "warning", "draft_approved", "Human approved a draft; delivery is not implemented", 
                      {"draft_id": draft_id, "approved_by": approved_by})

    def set_lead_status(self, project_id: str, lead_id: int, next_status: str, changed_by: str) -> None:
        allowed = {"new", "verified", "qualified", "draft", "approved", "sent", "response_received", "handed_off", "refused", "excluded", "rejected"}
        if next_status not in allowed:
            raise ValueError(f"Unsupported lead status: {next_status}")
        if not changed_by.strip():
            raise ValueError("changed_by is required for an auditable manual status change")
        transitions = {
            "new": {"verified", "qualified", "rejected", "excluded", "refused"},
            "verified": {"qualified", "rejected", "excluded", "refused"},
            "qualified": {"draft", "handed_off", "refused", "excluded"},
            "draft": {"approved", "qualified", "rejected", "excluded", "refused"},
            "approved": {"sent", "qualified", "refused", "excluded"},
            "sent": {"response_received", "handed_off", "refused"},
            "response_received": {"handed_off", "refused", "qualified"},
            "handed_off": {"qualified", "refused", "excluded"},
            "rejected": {"verified", "excluded"},
            "refused": {"excluded"},
            "excluded": set(),
        }
        with self.db.connect() as conn:
            lead = conn.execute("SELECT * FROM leads WHERE id=? AND project_id=?", (lead_id, project_id)).fetchone()
            if not lead:
                raise ValueError("Lead not found in this project")
            current = lead["status"]
            if next_status not in transitions.get(current, set()):
                raise ValueError(f"Invalid lead status transition: {current} -> {next_status}")
            if next_status in {"qualified", "draft", "approved", "sent"} and lead["qualification"] != "qualified":
                raise ValueError("This lead is not currently qualified under the ICP")
            if next_status == "draft":
                has_draft = conn.execute("SELECT 1 FROM message_drafts WHERE lead_id=? LIMIT 1", (lead_id,)).fetchone()
                if not has_draft:
                    raise ValueError("A draft must exist before moving the lead to draft status")
            if next_status == "approved":
                has_approved = conn.execute("SELECT 1 FROM message_drafts WHERE lead_id=? AND status='approved' LIMIT 1", (lead_id,)).fetchone()
                if not has_approved:
                    raise ValueError("A message draft must have a human approval before this status")
            if next_status == "sent":
                has_approved = conn.execute("SELECT 1 FROM message_drafts WHERE lead_id=? AND status='approved' LIMIT 1", (lead_id,)).fetchone()
                if not has_approved:
                    raise ValueError("Cannot mark as sent without an approved draft")
            conn.execute("UPDATE leads SET status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?", (next_status, lead_id))
        self.db.event(project_id, "warning", "lead_status_changed", "Lead status manually changed",
                      {"lead_id": lead_id, "from": current, "to": next_status, "changed_by": changed_by,
                       "manual_confirmation_only": next_status == "sent"})

    def report(self, project_id: str) -> dict:
        with self.db.connect() as conn:
            totals = conn.execute("""SELECT COUNT(*) total,
                SUM(CASE WHEN qualification='qualified' THEN 1 ELSE 0 END) qualified,
                SUM(CASE WHEN qualification='rejected' THEN 1 ELSE 0 END) rejected,
                SUM(CASE WHEN qualification='excluded' THEN 1 ELSE 0 END) excluded FROM leads WHERE project_id=?""",
                                  (project_id,)).fetchone()
            status_rows = conn.execute("SELECT status,COUNT(*) n FROM leads WHERE project_id=? GROUP BY status", (project_id,)).fetchall()
            drafts = conn.execute("SELECT status,COUNT(*) n FROM message_drafts WHERE project_id=? GROUP BY status", (project_id,)).fetchall()
            sources = conn.execute("SELECT COUNT(*) n FROM lead_sources s JOIN leads l ON l.id=s.lead_id WHERE l.project_id=?", (project_id,)).fetchone()["n"]
            errors = conn.execute("SELECT COUNT(*) n FROM events WHERE project_id=? AND level='error'", (project_id,)).fetchone()["n"]
            spend = conn.execute("SELECT COALESCE(SUM(amount_usd),0) usd FROM spend WHERE project_id=?", (project_id,)).fetchone()["usd"]
        return {"project_id": project_id, "leads": {k: int(totals[k] or 0) for k in ("total", "qualified", "rejected", "excluded")},
                "lead_statuses": {r["status"]: r["n"] for r in status_rows}, "source_records": int(sources),
                "draft_statuses": {r["status"]: r["n"] for r in drafts}, "project_spend_usd": round(float(spend), 6),
                "error_events": int(errors), "outbound_delivery": "not implemented; no messages sent"}


def classify_reply(text: str) -> dict:
    """Transparent keyword heuristic only; it never sends or changes a lead status."""
    value = (text or "").casefold()
    rules = [
        ("opt_out", ("unsubscribe", "remove me", "stop emailing", "не пишите", "отпис", "не связывайтесь")),
        ("positive", ("interested", "send details", "send information", "давайте обсудим", "интересно", "пришлите информацию")),
        ("negative", ("not interested", "no thanks", "не интересно", "неактуально", "не интересует")),
        ("question", ("how much", "price", "minimum order", "какая цена", "сколько стоит", "минимальная партия")),
        ("meeting_request", ("meeting", "schedule a call", "созвон", "встреч", "поговорить")),
    ]
    for label, terms in rules:
        hits = [term for term in terms if term in value]
        if hits:
            return {"classification": label, "matched_terms": hits, "method": "keyword_heuristic", "requires_human_review": True}
    return {"classification": "unknown", "matched_terms": [], "method": "keyword_heuristic", "requires_human_review": True}
```
