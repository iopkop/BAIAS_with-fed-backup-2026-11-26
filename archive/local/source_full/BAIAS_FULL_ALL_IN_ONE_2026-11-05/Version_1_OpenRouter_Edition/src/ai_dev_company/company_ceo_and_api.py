"""BAIAS v1.3 — Изоляция компаний, шлюз ключей, Общий CEO, Ежемесячный цикл и REST API."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
from typing import Any, Sequence
import uuid

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

VALID_DEPARTMENTS: tuple[str, ...] = ("finance", "accounting", "development", "it")

BAIAS_MODES: dict[str, dict[str, Any]] = {
    "A": {
        "code": "A",
        "slug": "startup_from_scratch",
        "title": "Создание стартапа с нуля",
        "description": (
            "Полный цикл запуска нового бизнеса: от идеи и финансовой модели "
            "до архитектуры продукта, учётной политики и ИТ-инфраструктуры."
        ),
        "default_departments": ["finance", "accounting", "development", "it"],
        "base_monthly_price_usd": 190.0,
    },
    "B": {
        "code": "B",
        "slug": "new_project_in_company",
        "title": "Новый проект в существующей компании",
        "description": (
            "Запуск нового направления или продукта внутри действующего бизнеса "
            "с учётом текущих лимитов, бюджетов и инфраструктуры компании."
        ),
        "default_departments": ["finance", "development", "it"],
        "base_monthly_price_usd": 240.0,
    },
    "C": {
        "code": "C",
        "slug": "problem_resolution",
        "title": "Решение конкретной проблемы",
        "description": (
            "Точечная антикризисная или операционная задача с вовлечением "
            "одного ведущего или нескольких смежных отделов."
        ),
        "default_departments": ["finance", "development"],
        "base_monthly_price_usd": 150.0,
    },
    "D": {
        "code": "D",
        "slug": "monthly_company_assistant",
        "title": "Помощник основной компании",
        "description": (
            "Регулярное ежемесячное сопровождение бизнеса: приём выписок и фактов, "
            "отчёты и акты отделов, кросс-проверка метрик и сводка Общего CEO."
        ),
        "default_departments": ["finance", "accounting", "development", "it"],
        "base_monthly_price_usd": 290.0,
    },
}

MODE_ALIASES: dict[str, str] = {
    "A": "A",
    "MODE_A": "A",
    "A_STARTUP_FROM_SCRATCH": "A",
    "STARTUP_FROM_SCRATCH": "A",
    "B": "B",
    "MODE_B": "B",
    "B_NEW_PROJECT_IN_COMPANY": "B",
    "NEW_PROJECT_IN_COMPANY": "B",
    "C": "C",
    "MODE_C": "C",
    "C_PROBLEM_RESOLUTION": "C",
    "PROBLEM_RESOLUTION": "C",
    "D": "D",
    "MODE_D": "D",
    "D_MONTHLY_ASSISTANT": "D",
    "MONTHLY_COMPANY_ASSISTANT": "D",
    "ASSISTANT": "D",
}

DEPARTMENT_MONTHLY_PRICES_USD: dict[str, float] = {
    "finance": 80.0,
    "accounting": 70.0,
    "development": 110.0,
    "it": 90.0,
}

SAFE_COMPANY_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{1,62}$")
SAFE_FILENAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,120}$")

GENERIC_API_KEY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\bsk-[a-zA-Z0-9_-]{8,}\b"),
    re.compile(r"\bor-[a-zA-Z0-9_-]{8,}\b"),
    re.compile(r"\bai-[a-zA-Z0-9_-]{8,}\b"),
    re.compile(r"\bgsk_[a-zA-Z0-9_-]{8,}\b"),
    re.compile(r"\bxai-[a-zA-Z0-9_-]{8,}\b"),
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_mode(mode: str) -> str:
    if not isinstance(mode, str) or not mode.strip():
        raise ValueError("Mode must be a non-empty string.")
    cleaned = mode.strip().upper()
    if cleaned not in MODE_ALIASES:
        raise ValueError(
            f"Unsupported mode '{mode}'. Valid modes: {sorted(BAIAS_MODES.keys())}"
        )
    return MODE_ALIASES[cleaned]


def normalize_departments(departments: Sequence[str] | str | None) -> list[str]:
    if departments is None:
        return list(VALID_DEPARTMENTS)
    if isinstance(departments, str):
        raw_list = [departments]
    else:
        raw_list = list(departments)
    if not raw_list:
        raise ValueError("At least one target department must be specified.")
    result: list[str] = []
    for dept in raw_list:
        if not isinstance(dept, str):
            raise ValueError("Department identifier must be a string.")
        norm = dept.strip().lower()
        if norm not in VALID_DEPARTMENTS:
            raise ValueError(
                f"Unknown department '{dept}'. Valid departments: {VALID_DEPARTMENTS}"
            )
        if norm not in result:
            result.append(norm)
    return result


@dataclass
class ExecutionContext:
    company_id: str
    mode: str
    is_demo: bool
    provider: str
    masked_key: str | None
    quota_limit: int | None
    quota_used: int
    quota_remaining: int | None
    watermark: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)


@dataclass
class DisputeOption:
    option_id: str
    title: str
    action_summary: str
    financial_impact_usd: float
    timeline_impact: str
    risk_consequence: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DisputeCard:
    dispute_id: str
    company_id: str
    period: str
    severity: str
    departments_involved: list[str]
    metric_name: str
    expected_limit: float
    actual_requested: float
    delta: float
    summary: str
    options: list[DisputeOption]
    requires_human_decision: bool = True
    status: str = "OPEN_FOR_CLIENT_DECISION"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["options"] = [opt.to_dict() for opt in self.options]
        return data

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)


@dataclass
class DepartmentMonthlyReport:
    department: str
    period: str
    head_agent: str
    status: str
    planned_expenses: float
    approved_limit: float
    key_metrics: dict[str, Any]
    deliverables: list[str]
    acceptance_act_id: str
    acceptance_act_title: str
    requires_client_signature: bool
    is_demo: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)


@dataclass
class MonthlyExecutiveSummary:
    summary_id: str
    company_id: str
    period: str
    active_mode: str
    is_demo: bool
    execution_context: dict[str, Any]
    updated_profile_facts: dict[str, Any]
    department_reports: dict[str, dict[str, Any]]
    acceptance_acts: list[dict[str, Any]]
    disputes: list[dict[str, Any]]
    decisions_requiring_signature: list[dict[str, Any]]
    executive_narrative: str
    artifact_filename: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def __getitem__(self, item: str) -> Any:
        return getattr(self, item)


class PathTraversalError(ValueError):
    """Исключение при попытке выхода за пределы изолированного каталога компании."""


class CompanyNotFoundError(KeyError):
    """Исключение при обращении к несуществующему инстансу компании."""


class CompanyInstanceManager:
    """Управляет изолированными каталогами и SQLite-базами компаний (`DEL-01`)."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.instances_dir = (self.root_dir / "instances").resolve()
        self.instances_dir.mkdir(parents=True, exist_ok=True)

    def validate_company_id(self, company_id: str) -> str:
        if not isinstance(company_id, str) or not company_id:
            raise PathTraversalError("company_id must be a non-empty string.")
        if (
            ".." in company_id
            or "/" in company_id
            or "\\" in company_id
            or "\x00" in company_id
            or company_id.startswith(".")
        ):
            raise PathTraversalError(
                f"Path traversal attempt detected in company_id: {company_id!r}"
            )
        if not SAFE_COMPANY_ID_RE.match(company_id):
            raise PathTraversalError(
                f"Invalid company_id format: {company_id!r}. "
                "Allowed characters: alphanumeric, '_', '-' (2..63 chars)."
            )
        candidate = (self.instances_dir / company_id).resolve()
        try:
            candidate.relative_to(self.instances_dir)
        except ValueError as exc:
            raise PathTraversalError(
                f"Resolved path escapes instances directory for {company_id!r}"
            ) from exc
        if candidate.parent != self.instances_dir:
            raise PathTraversalError(
                f"Nested directory traversal is prohibited for {company_id!r}"
            )
        return company_id

    def get_instance_dir(self, company_id: str, must_exist: bool = False) -> Path:
        clean_id = self.validate_company_id(company_id)
        instance_dir = (self.instances_dir / clean_id).resolve()
        if must_exist and not (instance_dir / "company.sqlite3").exists():
            raise CompanyNotFoundError(f"Company instance '{clean_id}' does not exist.")
        return instance_dir

    def get_db_path(self, company_id: str, must_exist: bool = True) -> Path:
        instance_dir = self.get_instance_dir(company_id, must_exist=must_exist)
        return instance_dir / "company.sqlite3"

    def get_workspace_dir(self, company_id: str, must_exist: bool = True) -> Path:
        instance_dir = self.get_instance_dir(company_id, must_exist=must_exist)
        ws_dir = (instance_dir / "workspace").resolve()
        try:
            ws_dir.relative_to(instance_dir)
        except ValueError as exc:
            raise PathTraversalError("Workspace directory escapes instance root.") from exc
        return ws_dir

    def resolve_workspace_file(
        self, company_id: str, relative_filename: str, must_exist: bool = True
    ) -> Path:
        ws_dir = self.get_workspace_dir(company_id, must_exist=must_exist)
        if (
            not isinstance(relative_filename, str)
            or not relative_filename
            or ".." in relative_filename
            or "/" in relative_filename
            or "\\" in relative_filename
            or "\x00" in relative_filename
            or relative_filename.startswith(".")
        ):
            raise PathTraversalError(
                f"Invalid or unsafe workspace filename: {relative_filename!r}"
            )
        if not SAFE_FILENAME_RE.match(relative_filename):
            raise PathTraversalError(
                f"Filename contains disallowed characters: {relative_filename!r}"
            )
        target = (ws_dir / relative_filename).resolve()
        try:
            target.relative_to(ws_dir)
        except ValueError as exc:
            raise PathTraversalError(
                f"Workspace file escapes company workspace: {relative_filename!r}"
            ) from exc
        return target

    def connect_db(self, company_id: str, must_exist: bool = True) -> sqlite3.Connection:
        db_path = self.get_db_path(company_id, must_exist=must_exist)
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _init_schema(self, conn: sqlite3.Connection) -> None:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS company_meta (
                company_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                current_mode TEXT NOT NULL,
                connected_departments_json TEXT NOT NULL,
                demo_quota_limit INTEGER NOT NULL DEFAULT 5,
                demo_quota_used INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS mode_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                old_mode TEXT NOT NULL,
                new_mode TEXT NOT NULL,
                reason TEXT NOT NULL,
                switched_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS company_facts (
                fact_key TEXT PRIMARY KEY,
                fact_value_json TEXT NOT NULL,
                source TEXT NOT NULL,
                period TEXT,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS artifacts (
                artifact_id TEXT PRIMARY KEY,
                filename TEXT NOT NULL UNIQUE,
                artifact_type TEXT NOT NULL,
                is_demo INTEGER NOT NULL,
                metadata_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS api_keys (
                provider TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                salt_hex TEXT NOT NULL,
                nonce_hex TEXT NOT NULL,
                ciphertext_hex TEXT NOT NULL,
                auth_tag_hex TEXT NOT NULL,
                masked_key TEXT NOT NULL,
                key_fingerprint TEXT NOT NULL,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS task_queue (
                task_id TEXT PRIMARY KEY,
                company_id TEXT NOT NULL,
                title TEXT NOT NULL,
                verbatim_text TEXT NOT NULL,
                task_scope TEXT NOT NULL,
                lead_department TEXT NOT NULL,
                participant_departments_json TEXT NOT NULL,
                target_departments_json TEXT NOT NULL,
                created_by TEXT NOT NULL,
                source_mode TEXT NOT NULL,
                priority TEXT NOT NULL,
                status TEXT NOT NULL,
                is_demo INTEGER NOT NULL,
                metadata_json TEXT NOT NULL,
                resolution_summary TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS monthly_cycles (
                cycle_id TEXT PRIMARY KEY,
                period TEXT NOT NULL,
                is_demo INTEGER NOT NULL,
                summary_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        conn.commit()

    def create_company(
        self,
        company_id: str,
        name: str | None = None,
        mode: str = "A",
        connected_departments: Sequence[str] | None = None,
        initial_facts: dict[str, Any] | None = None,
        demo_quota_limit: int = 5,
    ) -> dict[str, Any]:
        clean_id = self.validate_company_id(company_id)
        canonical_mode = normalize_mode(mode)
        departments = (
            normalize_departments(connected_departments)
            if connected_departments is not None
            else list(BAIAS_MODES[canonical_mode]["default_departments"])
        )
        instance_dir = self.get_instance_dir(clean_id, must_exist=False)
        workspace_dir = instance_dir / "workspace"
        instance_dir.mkdir(parents=True, exist_ok=True)
        workspace_dir.mkdir(parents=True, exist_ok=True)

        now = _utc_now_iso()
        display_name = (name or clean_id).strip()
        with self.connect_db(clean_id, must_exist=False) as conn:
            self._init_schema(conn)
            existing = conn.execute(
                "SELECT company_id FROM company_meta WHERE company_id = ?",
                (clean_id,),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO company_meta (
                        company_id, name, current_mode, connected_departments_json,
                        demo_quota_limit, demo_quota_used, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        clean_id,
                        display_name,
                        canonical_mode,
                        json.dumps(departments, ensure_ascii=False),
                        int(demo_quota_limit),
                        now,
                        now,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE company_meta
                    SET name = ?, current_mode = ?, connected_departments_json = ?, updated_at = ?
                    WHERE company_id = ?
                    """,
                    (
                        display_name,
                        canonical_mode,
                        json.dumps(departments, ensure_ascii=False),
                        now,
                        clean_id,
                    ),
                )
            if initial_facts:
                for k, v in initial_facts.items():
                    conn.execute(
                        """
                        INSERT INTO company_facts (fact_key, fact_value_json, source, period, updated_at)
                        VALUES (?, ?, 'initial_profile', NULL, ?)
                        ON CONFLICT(fact_key) DO UPDATE SET
                            fact_value_json = excluded.fact_value_json,
                            source = excluded.source,
                            updated_at = excluded.updated_at
                        """,
                        (str(k), json.dumps(v, ensure_ascii=False), now),
                    )
            conn.commit()
        return self.get_company(clean_id)

    def list_companies(self) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        if not self.instances_root.exists():
            return results
        for child in sorted(self.instances_root.iterdir()):
            if child.is_dir() and (child / "company.sqlite3").exists():
                try:
                    results.append(self.get_company(child.name))
                except Exception:
                    continue
        return results

    def get_company(self, company_id: str) -> dict[str, Any]:
        clean_id = self.validate_company_id(company_id)
        db_path = self.get_db_path(clean_id, must_exist=True)
        ws_dir = self.get_workspace_dir(clean_id, must_exist=True)
        with self.connect_db(clean_id, must_exist=True) as conn:
            row = conn.execute(
                "SELECT * FROM company_meta WHERE company_id = ?", (clean_id,)
            ).fetchone()
            if row is None:
                raise CompanyNotFoundError(f"Company '{clean_id}' metadata not found.")
            facts_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM company_facts"
            ).fetchone()["cnt"]
            artifacts_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM artifacts"
            ).fetchone()["cnt"]
            tasks_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM task_queue"
            ).fetchone()["cnt"]
            keys_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM api_keys WHERE is_active = 1"
            ).fetchone()["cnt"]
            history_rows = conn.execute(
                "SELECT old_mode, new_mode, reason, switched_at FROM mode_history ORDER BY id ASC"
            ).fetchall()

        mode_code = row["current_mode"]
        return {
            "company_id": row["company_id"],
            "name": row["name"],
            "current_mode": mode_code,
            "mode_info": BAIAS_MODES[mode_code],
            "connected_departments": json.loads(row["connected_departments_json"]),
            "demo_quota_limit": row["demo_quota_limit"],
            "demo_quota_used": row["demo_quota_used"],
            "db_path": str(db_path),
            "workspace_dir": str(ws_dir),
            "counts": {
                "facts": facts_count,
                "artifacts": artifacts_count,
                "tasks": tasks_count,
                "active_keys": keys_count,
            },
            "mode_history": [dict(r) for r in history_rows],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def switch_mode(
        self,
        company_id: str,
        new_mode: str,
        reason: str = "client_switch",
        connected_departments: Sequence[str] | None = None,
    ) -> dict[str, Any]:
        clean_id = self.validate_company_id(company_id)
        target_mode = normalize_mode(new_mode)
        now = _utc_now_iso()
        with self.connect_db(clean_id, must_exist=True) as conn:
            row = conn.execute(
                "SELECT current_mode, connected_departments_json FROM company_meta WHERE company_id = ?",
                (clean_id,),
            ).fetchone()
            if row is None:
                raise CompanyNotFoundError(f"Company '{clean_id}' not found.")
            old_mode = row["current_mode"]
            if connected_departments is not None:
                depts = normalize_departments(connected_departments)
            else:
                existing_depts = json.loads(row["connected_departments_json"])
                for d in BAIAS_MODES[target_mode]["default_departments"]:
                    if d not in existing_depts:
                        existing_depts.append(d)
                depts = existing_depts

            conn.execute(
                """
                UPDATE company_meta
                SET current_mode = ?, connected_departments_json = ?, updated_at = ?
                WHERE company_id = ?
                """,
                (
                    target_mode,
                    json.dumps(depts, ensure_ascii=False),
                    now,
                    clean_id,
                ),
            )
            conn.execute(
                """
                INSERT INTO mode_history (old_mode, new_mode, reason, switched_at)
                VALUES (?, ?, ?, ?)
                """,
                (old_mode, target_mode, reason or "client_switch", now),
            )
            conn.commit()
        return self.get_company(clean_id)

    def upsert_facts(
        self,
        company_id: str,
        facts: dict[str, Any],
        source: str = "user_confirmed",
        period: str | None = None,
    ) -> dict[str, Any]:
        clean_id = self.validate_company_id(company_id)
        now = _utc_now_iso()
        with self.connect_db(clean_id, must_exist=True) as conn:
            for k, v in facts.items():
                conn.execute(
                    """
                    INSERT INTO company_facts (fact_key, fact_value_json, source, period, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(fact_key) DO UPDATE SET
                        fact_value_json = excluded.fact_value_json,
                        source = excluded.source,
                        period = COALESCE(excluded.period, company_facts.period),
                        updated_at = excluded.updated_at
                    """,
                    (str(k), json.dumps(v, ensure_ascii=False), source, period, now),
                )
            conn.commit()
        return self.get_facts(clean_id)

    def get_facts(self, company_id: str) -> dict[str, Any]:
        clean_id = self.validate_company_id(company_id)
        with self.connect_db(clean_id, must_exist=True) as conn:
            rows = conn.execute(
                "SELECT fact_key, fact_value_json FROM company_facts ORDER BY fact_key ASC"
            ).fetchall()
        return {row["fact_key"]: json.loads(row["fact_value_json"]) for row in rows}

    def save_artifact(
        self,
        company_id: str,
        filename: str,
        content: str | dict[str, Any],
        artifact_type: str = "report",
        is_demo: bool = True,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean_id = self.validate_company_id(company_id)
        file_path = self.resolve_workspace_file(clean_id, filename, must_exist=True)
        meta = dict(metadata or {})
        meta["is_demo"] = bool(is_demo)
        if bool(is_demo):
            meta["watermark"] = "DEMO MODE — NOT FOR PRODUCTION SIGN-OFF"

        if isinstance(content, dict):
            payload = dict(content)
            payload["is_demo"] = bool(is_demo)
            serialized = json.dumps(payload, ensure_ascii=False, indent=2)
        else:
            prefix = "[DEMO ARTIFACT]\n" if is_demo and not str(content).startswith("[DEMO") else ""
            serialized = f"{prefix}{content}"

        file_path.write_text(serialized, encoding="utf-8")
        now = _utc_now_iso()
        artifact_id = f"art_{uuid.uuid4().hex[:12]}"
        with self.connect_db(clean_id, must_exist=True) as conn:
            conn.execute(
                """
                INSERT INTO artifacts (artifact_id, filename, artifact_type, is_demo, metadata_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(filename) DO UPDATE SET
                    artifact_type = excluded.artifact_type,
                    is_demo = excluded.is_demo,
                    metadata_json = excluded.metadata_json,
                    created_at = excluded.created_at
                """,
                (
                    artifact_id,
                    filename,
                    artifact_type,
                    1 if is_demo else 0,
                    json.dumps(meta, ensure_ascii=False),
                    now,
                ),
            )
            conn.commit()
        return {
            "artifact_id": artifact_id,
            "company_id": clean_id,
            "filename": filename,
            "path": str(file_path),
            "artifact_type": artifact_type,
            "is_demo": bool(is_demo),
            "metadata": meta,
            "created_at": now,
        }

    def list_artifacts(self, company_id: str) -> list[dict[str, Any]]:
        clean_id = self.validate_company_id(company_id)
        ws_dir = self.get_workspace_dir(clean_id, must_exist=True)
        with self.connect_db(clean_id, must_exist=True) as conn:
            rows = conn.execute(
                """
                SELECT artifact_id, filename, artifact_type, is_demo, metadata_json, created_at
                FROM artifacts
                ORDER BY created_at ASC
                """
            ).fetchall()
        return [
            {
                "artifact_id": r["artifact_id"],
                "company_id": clean_id,
                "filename": r["filename"],
                "path": str(ws_dir / r["filename"]),
                "artifact_type": r["artifact_type"],
                "is_demo": bool(r["is_demo"]),
                "metadata": json.loads(r["metadata_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def read_artifact(self, company_id: str, filename: str) -> dict[str, Any]:
        clean_id = self.validate_company_id(company_id)
        file_path = self.resolve_workspace_file(clean_id, filename, must_exist=True)
        if not file_path.exists():
            raise FileNotFoundError(
                f"Artifact '{filename}' not found in workspace of '{clean_id}'."
            )
        with self.connect_db(clean_id, must_exist=True) as conn:
            row = conn.execute(
                "SELECT artifact_id, filename, artifact_type, is_demo, metadata_json, created_at "
                "FROM artifacts WHERE filename = ?",
                (filename,),
            ).fetchone()
        raw_text = file_path.read_text(encoding="utf-8")
        return {
            "artifact_id": row["artifact_id"] if row else None,
            "company_id": clean_id,
            "filename": filename,
            "is_demo": bool(row["is_demo"]) if row else ("[DEMO" in raw_text),
            "metadata": json.loads(row["metadata_json"]) if row else {},
            "content": raw_text,
        }


class CryptoIntegrityError(ValueError):
    """Ошибка проверки целостности HMAC-SHA256 тега при расшифровке ключа."""


class ClientKeyVault:
    """Хранилище и шлюз API-ключей клиента (`DEL-02`, `DEL-03`)."""

    PBKDF2_ITERATIONS = 100_000

    def __init__(
        self,
        instance_manager: CompanyInstanceManager,
        platform_secret: str | bytes | None = None,
    ) -> None:
        self.instance_manager = instance_manager
        secret_source = (
            platform_secret
            or os.environ.get("BAIAS_PLATFORM_MASTER_KEY")
            or "baias-default-platform-master-secret-v1.3-high-entropy"
        )
        self._master_secret: bytes = (
            secret_source.encode("utf-8")
            if isinstance(secret_source, str)
            else bytes(secret_source)
        )
        self._known_masks_by_raw: dict[str, str] = {}

    @staticmethod
    def mask_raw_key(raw_key: str) -> str:
        cleaned = raw_key.strip()
        if len(cleaned) <= 8:
            return f"{cleaned[:2]}...{cleaned[-2:]}" if len(cleaned) >= 4 else "***"
        if cleaned.startswith("sk-or-"):
            prefix = "sk-or-"
        elif cleaned.startswith("sk-"):
            prefix = cleaned[:6]
        else:
            prefix = cleaned[:5]
        suffix = cleaned[-4:]
        return f"{prefix}...{suffix}"

    def _derive_keys(self, salt: bytes, company_id: str) -> tuple[bytes, bytes]:
        contextual_secret = self._master_secret + b":" + company_id.encode("utf-8")
        derived = hashlib.pbkdf2_hmac(
            "sha256",
            contextual_secret,
            salt,
            self.PBKDF2_ITERATIONS,
            dklen=64,
        )
        return derived[:32], derived[32:]

    @staticmethod
    def _xor_keystream(enc_key: bytes, nonce: bytes, data: bytes) -> bytes:
        out = bytearray(len(data))
        offset = 0
        counter = 0
        while offset < len(data):
            counter_bytes = counter.to_bytes(8, byteorder="big")
            keystream_block = hmac.new(
                enc_key, nonce + counter_bytes, hashlib.sha256
            ).digest()
            block_len = min(len(keystream_block), len(data) - offset)
            for i in range(block_len):
                out[offset + i] = data[offset + i] ^ keystream_block[i]
            offset += block_len
            counter += 1
        return bytes(out)

    def _encrypt(self, company_id: str, plaintext: str) -> tuple[str, str, str, str]:
        salt = secrets.token_bytes(16)
        nonce = secrets.token_bytes(16)
        enc_key, mac_key = self._derive_keys(salt, company_id)
        pt_bytes = plaintext.encode("utf-8")
        ciphertext = self._xor_keystream(enc_key, nonce, pt_bytes)
        mac_payload = (
            company_id.encode("utf-8") + b"|" + salt + b"|" + nonce + b"|" + ciphertext
        )
        auth_tag = hmac.new(mac_key, mac_payload, hashlib.sha256).hexdigest()
        return salt.hex(), nonce.hex(), ciphertext.hex(), auth_tag

    def _decrypt(
        self,
        company_id: str,
        salt_hex: str,
        nonce_hex: str,
        ciphertext_hex: str,
        auth_tag_hex: str,
    ) -> str:
        salt = bytes.fromhex(salt_hex)
        nonce = bytes.fromhex(nonce_hex)
        ciphertext = bytes.fromhex(ciphertext_hex)
        enc_key, mac_key = self._derive_keys(salt, company_id)
        mac_payload = (
            company_id.encode("utf-8") + b"|" + salt + b"|" + nonce + b"|" + ciphertext
        )
        expected_tag = hmac.new(mac_key, mac_payload, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected_tag, auth_tag_hex):
            raise CryptoIntegrityError(
                f"HMAC-SHA256 authentication tag verification failed for company '{company_id}'."
            )
        pt_bytes = self._xor_keystream(enc_key, nonce, ciphertext)
        return pt_bytes.decode("utf-8")

    def store_key(
        self,
        company_id: str,
        provider: str,
        raw_key: str,
        label: str = "default",
    ) -> dict[str, Any]:
        clean_id = self.instance_manager.validate_company_id(company_id)
        if not isinstance(provider, str) or not provider.strip():
            raise ValueError("provider must be a non-empty string.")
        if not isinstance(raw_key, str) or len(raw_key.strip()) < 6:
            raise ValueError("raw_key must be at least 6 characters long.")

        clean_provider = provider.strip().lower()
        clean_key = raw_key.strip()
        masked = self.mask_raw_key(clean_key)
        fingerprint = hashlib.sha256(clean_key.encode("utf-8")).hexdigest()[:16]
        salt_hex, nonce_hex, ciphertext_hex, auth_tag_hex = self._encrypt(
            clean_id, clean_key
        )
        now = _utc_now_iso()

        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            conn.execute(
                """
                INSERT INTO api_keys (
                    provider, label, salt_hex, nonce_hex, ciphertext_hex,
                    auth_tag_hex, masked_key, key_fingerprint, is_active,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    label = excluded.label,
                    salt_hex = excluded.salt_hex,
                    nonce_hex = excluded.nonce_hex,
                    ciphertext_hex = excluded.ciphertext_hex,
                    auth_tag_hex = excluded.auth_tag_hex,
                    masked_key = excluded.masked_key,
                    key_fingerprint = excluded.key_fingerprint,
                    is_active = 1,
                    updated_at = excluded.updated_at
                """,
                (
                    clean_provider,
                    label.strip() or "default",
                    salt_hex,
                    nonce_hex,
                    ciphertext_hex,
                    auth_tag_hex,
                    masked,
                    fingerprint,
                    now,
                    now,
                ),
            )
            conn.commit()

        self._known_masks_by_raw[clean_key] = masked
        return {
            "company_id": clean_id,
            "provider": clean_provider,
            "label": label.strip() or "default",
            "masked_key": masked,
            "key_fingerprint": fingerprint,
            "is_active": True,
            "updated_at": now,
        }

    bind_key = store_key

    def get_masked_key(
        self, company_id: str, provider: str | None = None
    ) -> str | None:
        clean_id = self.instance_manager.validate_company_id(company_id)
        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            if provider:
                row = conn.execute(
                    """
                    SELECT masked_key FROM api_keys
                    WHERE provider = ? AND is_active = 1
                    """,
                    (provider.strip().lower(),),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT masked_key FROM api_keys
                    WHERE is_active = 1
                    ORDER BY updated_at DESC LIMIT 1
                    """
                ).fetchone()
        return row["masked_key"] if row else None

    def list_masked_keys(self, company_id: str) -> list[dict[str, Any]]:
        clean_id = self.instance_manager.validate_company_id(company_id)
        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            rows = conn.execute(
                """
                SELECT provider, label, masked_key, key_fingerprint, is_active, created_at, updated_at
                FROM api_keys
                WHERE is_active = 1
                ORDER BY provider ASC
                """
            ).fetchall()
        return [
            {
                "company_id": clean_id,
                "provider": r["provider"],
                "label": r["label"],
                "masked_key": r["masked_key"],
                "key_fingerprint": r["key_fingerprint"],
                "is_active": bool(r["is_active"]),
                "created_at": r["created_at"],
                "updated_at": r["updated_at"],
            }
            for r in rows
        ]

    def decrypt_key_for_gateway(
        self, company_id: str, provider: str | None = None
    ) -> str:
        clean_id = self.instance_manager.validate_company_id(company_id)
        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            if provider:
                row = conn.execute(
                    """
                    SELECT salt_hex, nonce_hex, ciphertext_hex, auth_tag_hex, masked_key
                    FROM api_keys
                    WHERE provider = ? AND is_active = 1
                    """,
                    (provider.strip().lower(),),
                ).fetchone()
            else:
                row = conn.execute(
                    """
                    SELECT salt_hex, nonce_hex, ciphertext_hex, auth_tag_hex, masked_key
                    FROM api_keys
                    WHERE is_active = 1
                    ORDER BY updated_at DESC LIMIT 1
                    """
                ).fetchone()
        if row is None:
            raise KeyError(f"No active API key found for company '{clean_id}'.")
        raw = self._decrypt(
            clean_id,
            row["salt_hex"],
            row["nonce_hex"],
            row["ciphertext_hex"],
            row["auth_tag_hex"],
        )
        self._known_masks_by_raw[raw] = row["masked_key"]
        return raw

    def sanitize_log(self, text: str, company_id: str | None = None) -> str:
        if not text:
            return text
        sanitized = str(text)

        if company_id is not None:
            try:
                clean_id = self.instance_manager.validate_company_id(company_id)
                with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
                    rows = conn.execute(
                        "SELECT salt_hex, nonce_hex, ciphertext_hex, auth_tag_hex, masked_key "
                        "FROM api_keys WHERE is_active = 1"
                    ).fetchall()
                for r in rows:
                    try:
                        raw = self._decrypt(
                            clean_id,
                            r["salt_hex"],
                            r["nonce_hex"],
                            r["ciphertext_hex"],
                            r["auth_tag_hex"],
                        )
                        self._known_masks_by_raw[raw] = r["masked_key"]
                    except CryptoIntegrityError:
                        continue
            except Exception:
                pass

        for raw_key, mask in sorted(
            self._known_masks_by_raw.items(), key=lambda kv: len(kv[0]), reverse=True
        ):
            if raw_key and raw_key in sanitized:
                sanitized = sanitized.replace(raw_key, mask)

        for pattern in GENERIC_API_KEY_PATTERNS:
            sanitized = pattern.sub(
                lambda m: self.mask_raw_key(m.group(0)), sanitized
            )
        return sanitized

    def resolve_execution_context(
        self,
        company_id: str,
        provider: str | None = None,
        consume_demo_quota: bool = False,
    ) -> ExecutionContext:
        clean_id = self.instance_manager.validate_company_id(company_id)
        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            meta = conn.execute(
                "SELECT demo_quota_limit, demo_quota_used FROM company_meta WHERE company_id = ?",
                (clean_id,),
            ).fetchone()
            if meta is None:
                raise CompanyNotFoundError(f"Company '{clean_id}' not found.")

            if provider:
                key_row = conn.execute(
                    """
                    SELECT provider, masked_key FROM api_keys
                    WHERE provider = ? AND is_active = 1
                    """,
                    (provider.strip().lower(),),
                ).fetchone()
            else:
                key_row = conn.execute(
                    """
                    SELECT provider, masked_key FROM api_keys
                    WHERE is_active = 1
                    ORDER BY updated_at DESC LIMIT 1
                    """
                ).fetchone()

            if key_row is not None:
                return ExecutionContext(
                    company_id=clean_id,
                    mode="CLIENT_KEY",
                    is_demo=False,
                    provider=key_row["provider"],
                    masked_key=key_row["masked_key"],
                    quota_limit=None,
                    quota_used=int(meta["demo_quota_used"]),
                    quota_remaining=None,
                    watermark=None,
                )

            quota_limit = int(meta["demo_quota_limit"])
            quota_used = int(meta["demo_quota_used"])
            if consume_demo_quota:
                if quota_used >= quota_limit:
                    raise PermissionError(
                        f"DEMO quota exhausted for company '{clean_id}' "
                        f"({quota_used}/{quota_limit}). Bind a client API key to continue."
                    )
                quota_used += 1
                conn.execute(
                    "UPDATE company_meta SET demo_quota_used = ?, updated_at = ? WHERE company_id = ?",
                    (quota_used, _utc_now_iso(), clean_id),
                )
                conn.commit()

            return ExecutionContext(
                company_id=clean_id,
                mode="DEMO",
                is_demo=True,
                provider="demo_sandbox",
                masked_key=None,
                quota_limit=quota_limit,
                quota_used=quota_used,
                quota_remaining=max(0, quota_limit - quota_used),
                watermark="DEMO MODE — LIMITED QUOTA",
            )


class CompanyTaskQueue:
    """Единая очередь задач компании в SQLite (`QUE-01`, `CORE-04`)."""

    def __init__(
        self,
        instance_manager: CompanyInstanceManager,
        key_vault: ClientKeyVault | None = None,
    ) -> None:
        self.instance_manager = instance_manager
        self.key_vault = key_vault or ClientKeyVault(instance_manager)

    def enqueue_task(
        self,
        company_id: str,
        title: str,
        verbatim_text: str,
        target_departments: Sequence[str] | str,
        created_by: str = "client",
        source_mode: str | None = None,
        priority: str = "normal",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        clean_id = self.instance_manager.validate_company_id(company_id)
        if not isinstance(title, str) or not title.strip():
            raise ValueError("Task title must be a non-empty string.")
        if not isinstance(verbatim_text, str) or not verbatim_text.strip():
            raise ValueError("verbatim_text must be a non-empty string.")

        departments = normalize_departments(target_departments)
        lead_department = departments[0]
        participant_departments = departments[1:]
        task_scope = "joint" if participant_departments else "single"

        exec_ctx = self.key_vault.resolve_execution_context(clean_id)
        company_info = self.instance_manager.get_company(clean_id)
        effective_mode = (
            normalize_mode(source_mode)
            if source_mode
            else company_info["current_mode"]
        )

        task_id = f"tsk_{uuid.uuid4().hex[:12]}"
        now = _utc_now_iso()
        meta_payload = dict(metadata or {})
        meta_payload["is_demo"] = exec_ctx.is_demo

        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            conn.execute(
                """
                INSERT INTO task_queue (
                    task_id, company_id, title, verbatim_text, task_scope,
                    lead_department, participant_departments_json, target_departments_json,
                    created_by, source_mode, priority, status, is_demo,
                    metadata_json, resolution_summary, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'QUEUED', ?, ?, NULL, ?, ?)
                """,
                (
                    task_id,
                    clean_id,
                    title.strip(),
                    verbatim_text,
                    task_scope,
                    lead_department,
                    json.dumps(participant_departments, ensure_ascii=False),
                    json.dumps(departments, ensure_ascii=False),
                    created_by.strip() or "client",
                    effective_mode,
                    priority.strip().lower() or "normal",
                    1 if exec_ctx.is_demo else 0,
                    json.dumps(meta_payload, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            conn.commit()
        return self.get_task(clean_id, task_id)

    def get_task(self, company_id: str, task_id: str) -> dict[str, Any]:
        clean_id = self.instance_manager.validate_company_id(company_id)
        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            row = conn.execute(
                "SELECT * FROM task_queue WHERE task_id = ? AND company_id = ?",
                (task_id, clean_id),
            ).fetchone()
        if row is None:
            raise KeyError(f"Task '{task_id}' not found in company '{clean_id}'.")
        return self._row_to_dict(row)

    def list_tasks(
        self,
        company_id: str,
        status: str | None = None,
        department: str | None = None,
    ) -> list[dict[str, Any]]:
        clean_id = self.instance_manager.validate_company_id(company_id)
        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM task_queue WHERE company_id = ? AND status = ? ORDER BY created_at ASC",
                    (clean_id, status.strip().upper()),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM task_queue WHERE company_id = ? ORDER BY created_at ASC",
                    (clean_id,),
                ).fetchall()
        tasks = [self._row_to_dict(r) for r in rows]
        if department:
            norm_dept = department.strip().lower()
            tasks = [t for t in tasks if norm_dept in t["target_departments"]]
        return tasks

    def update_task_status(
        self,
        company_id: str,
        task_id: str,
        status: str,
        resolution_summary: str | None = None,
    ) -> dict[str, Any]:
        clean_id = self.instance_manager.validate_company_id(company_id)
        now = _utc_now_iso()
        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            cur = conn.execute(
                """
                UPDATE task_queue
                SET status = ?, resolution_summary = COALESCE(?, resolution_summary), updated_at = ?
                WHERE task_id = ? AND company_id = ?
                """,
                (status.strip().upper(), resolution_summary, now, task_id, clean_id),
            )
            conn.commit()
            if cur.rowcount == 0:
                raise KeyError(f"Task '{task_id}' not found in company '{clean_id}'.")
        return self.get_task(clean_id, task_id)

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "task_id": row["task_id"],
            "company_id": row["company_id"],
            "title": row["title"],
            "verbatim_text": row["verbatim_text"],
            "task_scope": row["task_scope"],
            "lead_department": row["lead_department"],
            "participant_departments": json.loads(row["participant_departments_json"]),
            "target_departments": json.loads(row["target_departments_json"]),
            "created_by": row["created_by"],
            "source_mode": row["source_mode"],
            "priority": row["priority"],
            "status": row["status"],
            "is_demo": bool(row["is_demo"]),
            "metadata": json.loads(row["metadata_json"]),
            "resolution_summary": row["resolution_summary"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }


class CompanyCEO:
    """Общий CEO компании: оркестрация отделов и разрешение межотдельных конфликтов (`CORE-04`, `CORE-05`)."""

    def __init__(
        self,
        instance_manager: CompanyInstanceManager,
        key_vault: ClientKeyVault | None = None,
        task_queue: CompanyTaskQueue | None = None,
    ) -> None:
        self.instance_manager = instance_manager
        self.key_vault = key_vault or ClientKeyVault(instance_manager)
        self.task_queue = task_queue or CompanyTaskQueue(
            instance_manager, self.key_vault
        )

    def coordinate_task(self, company_id: str, task_id: str) -> dict[str, Any]:
        clean_id = self.instance_manager.validate_company_id(company_id)
        task = self.task_queue.get_task(clean_id, task_id)
        exec_ctx = self.key_vault.resolve_execution_context(
            clean_id, consume_demo_quota=True
        )

        lead = task["lead_department"]
        participants = task["participant_departments"]
        contributions: dict[str, str] = {
            lead: f"Lead department '{lead}' prepared primary deliverable for '{task['title']}'."
        }
        for part in participants:
            contributions[part] = (
                f"Participant department '{part}' verified constraints and co-signed section."
            )

        resolution_text = (
            f"Coordinated by General CEO (lead={lead}, participants={participants}, "
            f"mode={exec_ctx.mode}, is_demo={exec_ctx.is_demo})."
        )
        updated_task = self.task_queue.update_task_status(
            clean_id,
            task_id,
            status="COMPLETED",
            resolution_summary=resolution_text,
        )

        artifact_filename = f"task_{task_id}_result.json"
        artifact = self.instance_manager.save_artifact(
            clean_id,
            artifact_filename,
            {
                "task_id": task_id,
                "title": task["title"],
                "verbatim_text": task["verbatim_text"],
                "lead_department": lead,
                "participant_departments": participants,
                "contributions": contributions,
                "resolution_summary": resolution_text,
                "is_demo": exec_ctx.is_demo,
            },
            artifact_type="task_deliverable",
            is_demo=exec_ctx.is_demo,
            metadata={"task_id": task_id, "lead_department": lead},
        )
        return {
            "task": updated_task,
            "execution_context": exec_ctx.to_dict(),
            "contributions": contributions,
            "artifact": artifact,
        }

    def check_cross_department_consistency(
        self,
        company_id: str,
        period: str,
        department_metrics: dict[str, dict[str, Any]],
    ) -> list[DisputeCard]:
        clean_id = self.instance_manager.validate_company_id(company_id)
        disputes: list[DisputeCard] = []

        fin = department_metrics.get("finance", {})
        dev = department_metrics.get("development", {})
        it_dept = department_metrics.get("it", {})
        acc = department_metrics.get("accounting", {})

        total_available_limit = float(
            fin.get(
                "available_limit",
                fin.get("available_budget", fin.get("approved_limit", 100_000.0)),
            )
        )
        dev_limit = float(
            fin.get(
                "development_limit",
                dev.get("approved_limit", total_available_limit * 0.55),
            )
        )
        dev_planned = float(
            dev.get(
                "planned_expenses",
                dev.get("requested_budget", dev.get("sprint_cost", 0.0)),
            )
        )

        effective_dev_cap = min(dev_limit, total_available_limit)
        if dev_planned > effective_dev_cap:
            overrun = round(dev_planned - effective_dev_cap, 2)
            disputes.append(
                DisputeCard(
                    dispute_id=f"dsp_{uuid.uuid4().hex[:10]}",
                    company_id=clean_id,
                    period=period,
                    severity="HIGH",
                    departments_involved=["development", "finance"],
                    metric_name="development_planned_expenses_vs_finance_limit",
                    expected_limit=round(effective_dev_cap, 2),
                    actual_requested=round(dev_planned, 2),
                    delta=overrun,
                    summary=(
                        f"Плановые расходы отдела разработки ({dev_planned:,.2f}) "
                        f"превышают доступный лимит в финансовом отделе "
                        f"({effective_dev_cap:,.2f}) на {overrun:,.2f} за период {period}."
                    ),
                    options=[
                        DisputeOption(
                            option_id="OPT_CUT_SCOPE",
                            title="Урезать бэклог релиза до финансового лимита",
                            action_summary=(
                                f"Сократить объём работ в development на {overrun:,.2f} "
                                "и перенести второстепенные фичи на следующий месяц."
                            ),
                            financial_impact_usd=0.0,
                            timeline_impact="+3..4 недели к второстепенным фичам",
                            risk_consequence=(
                                "Соблюдение кассовой дисциплины и лимита finance, "
                                "но замедление вывода части функциональности."
                            ),
                        ),
                        DisputeOption(
                            option_id="OPT_EXPAND_BUDGET",
                            title="Увеличить лимит за счёт резерва компании",
                            action_summary=(
                                f"Согласовать в finance дополнительное выделение {overrun:,.2f} "
                                "из резервного фонда для сохранения темпа разработки."
                            ),
                            financial_impact_usd=overrun,
                            timeline_impact="Без сдвига сроков релиза",
                            risk_consequence=(
                                "Снижение подушки ликвидности компании и рост burn rate "
                                "в текущем расчётном месяце."
                            ),
                        ),
                        DisputeOption(
                            option_id="OPT_PHASED_MILESTONE",
                            title="Поэтапное финансирование с промежуточной приёмкой",
                            action_summary=(
                                f"Утвердить базовый лимит {effective_dev_cap:,.2f} сейчас, "
                                f"а транш {overrun:,.2f} разблокировать только при выполнении KPI."
                            ),
                            financial_impact_usd=round(overrun * 0.5, 2),
                            timeline_impact="+1 неделя на промежуточный аудит",
                            risk_consequence=(
                                "Сбалансированный риск: контроль ликвидности при сохранении "
                                "ключевого критического пути."
                            ),
                        ),
                    ],
                )
            )

        it_limit = float(
            fin.get("it_limit", it_dept.get("approved_limit", total_available_limit * 0.25))
        )
        it_planned = float(
            it_dept.get("planned_expenses", it_dept.get("infra_cost", 0.0))
        )
        if it_planned > it_limit and it_limit > 0:
            overrun_it = round(it_planned - it_limit, 2)
            disputes.append(
                DisputeCard(
                    dispute_id=f"dsp_{uuid.uuid4().hex[:10]}",
                    company_id=clean_id,
                    period=period,
                    severity="MEDIUM",
                    departments_involved=["it", "finance"],
                    metric_name="it_planned_expenses_vs_finance_limit",
                    expected_limit=round(it_limit, 2),
                    actual_requested=round(it_planned, 2),
                    delta=overrun_it,
                    summary=(
                        f"Запрос ИТ-отдела на инфраструктуру и лицензии ({it_planned:,.2f}) "
                        f"превышает лимит финансового отдела ({it_limit:,.2f}) на {overrun_it:,.2f}."
                    ),
                    options=[
                        DisputeOption(
                            option_id="OPT_RIGHTSIZE_INFRA",
                            title="Оптимизировать облачные мощности (Right-sizing)",
                            action_summary="Отключить избыточные стенды и уложиться в текущий ИТ-лимит.",
                            financial_impact_usd=0.0,
                            timeline_impact="2 рабочих дня на реконфигурацию",
                            risk_consequence="Меньший запас по пиковой нагрузке при сохранении бюджета.",
                        ),
                        DisputeOption(
                            option_id="OPT_APPROVE_INFRA_CAPEX",
                            title="Утвердить расширение ИТ-лимита под SLA 99.95%",
                            action_summary=f"Утвердить бюджет ИТ на {overrun_it:,.2f}.",
                            financial_impact_usd=overrun_it,
                            timeline_impact="Мгновенное масштабирование",
                            risk_consequence="Высокая отказоустойчивость ценой роста OPEX.",
                        ),
                    ],
                )
            )

        total_planned_all = sum(
            float(dept_data.get("planned_expenses", 0.0))
            for dept_data in department_metrics.values()
        )
        if total_planned_all > total_available_limit and not any(
            d.metric_name == "development_planned_expenses_vs_finance_limit"
            and dev_planned > total_available_limit
            for d in disputes
        ):
            total_overrun = round(total_planned_all - total_available_limit, 2)
            disputes.append(
                DisputeCard(
                    dispute_id=f"dsp_{uuid.uuid4().hex[:10]}",
                    company_id=clean_id,
                    period=period,
                    severity="CRITICAL",
                    departments_involved=sorted(department_metrics.keys()),
                    metric_name="total_company_expenses_vs_available_limit",
                    expected_limit=round(total_available_limit, 2),
                    actual_requested=round(total_planned_all, 2),
                    delta=total_overrun,
                    summary=(
                        f"Суммарные плановые расходы всех отделов ({total_planned_all:,.2f}) "
                        f"превышают общий доступный лимит в finance ({total_available_limit:,.2f}) "
                        f"на {total_overrun:,.2f}."
                    ),
                    options=[
                        DisputeOption(
                            option_id="OPT_PROPORTIONAL_SEQUENCING",
                            title="Пропорциональное секвестирование необязательных статей",
                            action_summary=(
                                f"Сократить неприоритетные статьи отделов суммарно на {total_overrun:,.2f}."
                            ),
                            financial_impact_usd=0.0,
                            timeline_impact="+1..2 недели по некритичным задачам",
                            risk_consequence="Полная защита от кассового разрыва.",
                        ),
                        DisputeOption(
                            option_id="OPT_ATTRACT_BRIDGE_FINANCING",
                            title="Разрешить превышение за счёт оборотного резерва",
                            action_summary=(
                                f"Покрыть дефицит {total_overrun:,.2f} из резерва собственника/кредитной линии."
                            ),
                            financial_impact_usd=total_overrun,
                            timeline_impact="Все отделы работают по полному плану",
                            risk_consequence="Увеличение долговой/кассовой нагрузки в следующем периоде.",
                        ),
                    ],
                )
            )

        if "tax_obligation" in acc and "tax_reserve" in fin:
            tax_obligation = float(acc["tax_obligation"])
            tax_reserve = float(fin["tax_reserve"])
            if tax_obligation > tax_reserve:
                tax_gap = round(tax_obligation - tax_reserve, 2)
                disputes.append(
                    DisputeCard(
                        dispute_id=f"dsp_{uuid.uuid4().hex[:10]}",
                        company_id=clean_id,
                        period=period,
                        severity="HIGH",
                        departments_involved=["accounting", "finance"],
                        metric_name="accounting_tax_obligation_vs_finance_tax_reserve",
                        expected_limit=round(tax_reserve, 2),
                        actual_requested=round(tax_obligation, 2),
                        delta=tax_gap,
                        summary=(
                            f"Налоговое обязательство по расчёту бухгалтерии ({tax_obligation:,.2f}) "
                            f"выше резерва в финансовом плане ({tax_reserve:,.2f}) на {tax_gap:,.2f}."
                        ),
                        options=[
                            DisputeOption(
                                option_id="OPT_REPLENISH_TAX_RESERVE",
                                title="Дорезервировать сумму налогов в платёжном календаре",
                                action_summary=f"Перевести {tax_gap:,.2f} из свободного остатка в налоговый резерв.",
                                financial_impact_usd=tax_gap,
                                timeline_impact="Немедленно до даты уплаты налогов",
                                risk_consequence="Исключение штрафов и пеней ФНС/налогового органа.",
                            ),
                            DisputeOption(
                                option_id="OPT_TAX_INSTALLMENT_VERIFY",
                                title="Провести сверку льгот и перенести часть вычетов",
                                action_summary="Юридически подтвердить применение льготы/вычета в текущем периоде.",
                                financial_impact_usd=0.0,
                                timeline_impact="3 дня на подготовку пояснений",
                                risk_consequence="Требуется документальное подтверждение права на вычет.",
                            ),
                        ],
                    )
                )

        return disputes


class MonthlyAssistantCycle:
    """Сквозной ежемесячный цикл режима «Помощник основной компании» (Этап 6)."""

    DEPARTMENT_HEADS: dict[str, str] = {
        "finance": "CFO Agent (Глава финотдела)",
        "accounting": "Chief Accountant Agent (Главный бухгалтер)",
        "development": "CTO / VP Engineering Agent (Глава разработки)",
        "it": "CIO / Head of IT Agent (Глава ИТ-отдела)",
    }

    def __init__(
        self,
        instance_manager: CompanyInstanceManager,
        key_vault: ClientKeyVault | None = None,
        task_queue: CompanyTaskQueue | None = None,
        ceo: CompanyCEO | None = None,
    ) -> None:
        self.instance_manager = instance_manager
        self.key_vault = key_vault or ClientKeyVault(instance_manager)
        self.task_queue = task_queue or CompanyTaskQueue(
            instance_manager, self.key_vault
        )
        self.ceo = ceo or CompanyCEO(
            instance_manager, self.key_vault, self.task_queue
        )

    def run_cycle(
        self,
        company_id: str,
        period: str = "2026-10",
        monthly_input: dict[str, Any] | None = None,
    ) -> MonthlyExecutiveSummary:
        clean_id = self.instance_manager.validate_company_id(company_id)
        if not isinstance(period, str) or not re.match(r"^\d{4}-\d{2}$", period.strip()):
            raise ValueError("period must be in 'YYYY-MM' format (e.g. '2026-10').")
        clean_period = period.strip()

        payload = dict(monthly_input or {})
        exec_ctx = self.key_vault.resolve_execution_context(
            clean_id, consume_demo_quota=True
        )
        company = self.instance_manager.get_company(clean_id)
        connected_departments = normalize_departments(
            company.get("connected_departments") or VALID_DEPARTMENTS
        )

        statement_data = dict(payload.get("statement", {}))
        input_facts = dict(payload.get("facts", {}))
        revenue = float(
            statement_data.get("revenue", payload.get("revenue", 120_000.0))
        )
        cash_balance = float(
            statement_data.get("cash_balance", payload.get("cash_balance", 85_000.0))
        )
        available_limit = float(
            statement_data.get(
                "available_limit",
                payload.get("available_limit", payload.get("finance_limit", 60_000.0)),
            )
        )

        facts_to_update: dict[str, Any] = {
            f"period_{clean_period}_revenue": revenue,
            f"period_{clean_period}_cash_balance": cash_balance,
            f"period_{clean_period}_available_limit": available_limit,
            "last_processed_period": clean_period,
            **input_facts,
        }
        updated_profile_facts = self.instance_manager.upsert_facts(
            clean_id,
            facts_to_update,
            source=f"monthly_statement:{clean_period}",
            period=clean_period,
        )

        raw_dept_inputs: dict[str, dict[str, Any]] = dict(
            payload.get("departments", payload.get("department_metrics", {}))
        )
        if "development_planned_expenses" in payload:
            raw_dept_inputs.setdefault("development", {})["planned_expenses"] = float(
                payload["development_planned_expenses"]
            )
        if "finance_available_limit" in payload:
            available_limit = float(payload["finance_available_limit"])
            raw_dept_inputs.setdefault("finance", {})["available_limit"] = available_limit

        department_reports: dict[str, dict[str, Any]] = {}
        acceptance_acts: list[dict[str, Any]] = []
        normalized_metrics_for_reconciliation: dict[str, dict[str, Any]] = {}

        default_shares = {
            "finance": 0.12,
            "accounting": 0.10,
            "development": 0.50,
            "it": 0.20,
        }

        for dept in connected_departments:
            dept_in = dict(raw_dept_inputs.get(dept, {}))
            default_limit = round(available_limit * default_shares.get(dept, 0.25), 2)
            approved_limit = float(
                dept_in.get(
                    "approved_limit",
                    available_limit if dept == "finance" else default_limit,
                )
            )
            planned_expenses = float(
                dept_in.get("planned_expenses", round(default_limit * 0.95, 2))
            )

            if dept == "finance":
                metrics = {
                    "revenue": revenue,
                    "cash_balance": cash_balance,
                    "available_limit": float(
                        dept_in.get("available_limit", available_limit)
                    ),
                    "development_limit": float(
                        dept_in.get(
                            "development_limit",
                            raw_dept_inputs.get("development", {}).get(
                                "approved_limit", available_limit * 0.55
                            ),
                        )
                    ),
                    "it_limit": float(
                        dept_in.get(
                            "it_limit",
                            raw_dept_inputs.get("it", {}).get(
                                "approved_limit", available_limit * 0.25
                            ),
                        )
                    ),
                    "planned_expenses": planned_expenses,
                }
                if "tax_reserve" in dept_in:
                    metrics["tax_reserve"] = float(dept_in["tax_reserve"])
                deliverables = dept_in.get(
                    "deliverables",
                    [
                        f"Платёжный календарь и P&L за {clean_period}",
                        f"Контроль лимитов ликвидности ({metrics['available_limit']:,.2f})",
                    ],
                )
            elif dept == "accounting":
                tax_obligation = float(
                    dept_in.get("tax_obligation", round(revenue * 0.06, 2))
                )
                metrics = {
                    "planned_expenses": planned_expenses,
                    "approved_limit": approved_limit,
                    "tax_obligation": tax_obligation,
                    "primary_docs_verified": int(
                        dept_in.get("primary_docs_verified", 42)
                    ),
                }
                deliverables = dept_in.get(
                    "deliverables",
                    [
                        f"Реестр первичных документов и сверка выписки за {clean_period}",
                        f"Расчёт налоговых обязательств ({tax_obligation:,.2f})",
                    ],
                )
            elif dept == "development":
                metrics = {
                    "planned_expenses": planned_expenses,
                    "approved_limit": approved_limit,
                    "releases_completed": int(dept_in.get("releases_completed", 2)),
                    "velocity_story_points": int(
                        dept_in.get("velocity_story_points", 55)
                    ),
                }
                deliverables = dept_in.get(
                    "deliverables",
                    [
                        f"Релиз продуктового инкремента за {clean_period}",
                        f"План-бюджет спринтов разработки ({planned_expenses:,.2f})",
                    ],
                )
            else:
                metrics = {
                    "planned_expenses": planned_expenses,
                    "approved_limit": approved_limit,
                    "uptime_sla_percent": float(
                        dept_in.get("uptime_sla_percent", 99.95)
                    ),
                    "security_incidents": int(dept_in.get("security_incidents", 0)),
                }
                deliverables = dept_in.get(
                    "deliverables",
                    [
                        f"Отчёт SLA инфраструктуры и резервного копирования за {clean_period}",
                        f"Аудит доступов и безопасности ({clean_period})",
                    ],
                )

            normalized_metrics_for_reconciliation[dept] = metrics
            act_id = f"act_{clean_period.replace('-', '')}_{dept}"
            act_title = f"Акт приёмки работ отдела '{dept}' за {clean_period}"
            report = DepartmentMonthlyReport(
                department=dept,
                period=clean_period,
                head_agent=self.DEPARTMENT_HEADS.get(dept, f"Head of {dept}"),
                status="READY_FOR_ACCEPTANCE",
                planned_expenses=planned_expenses,
                approved_limit=approved_limit,
                key_metrics=metrics,
                deliverables=list(deliverables),
                acceptance_act_id=act_id,
                acceptance_act_title=act_title,
                requires_client_signature=True,
                is_demo=exec_ctx.is_demo,
            )
            department_reports[dept] = report.to_dict()
            acceptance_acts.append(
                {
                    "act_id": act_id,
                    "department": dept,
                    "period": clean_period,
                    "title": act_title,
                    "deliverables": list(deliverables),
                    "planned_expenses": planned_expenses,
                    "requires_client_signature": True,
                    "status": "PENDING_CLIENT_SIGNATURE",
                    "is_demo": exec_ctx.is_demo,
                }
            )

        dispute_cards = self.ceo.check_cross_department_consistency(
            clean_id, clean_period, normalized_metrics_for_reconciliation
        )
        disputes_serialized = [d.to_dict() for d in dispute_cards]

        decisions_requiring_signature: list[dict[str, Any]] = []
        for d in dispute_cards:
            decisions_requiring_signature.append(
                {
                    "decision_id": f"dec_{d.dispute_id}",
                    "decision_type": "DISPUTE_RESOLUTION",
                    "title": f"Разрешение межотдельного спора ({', '.join(d.departments_involved)})",
                    "summary": d.summary,
                    "options": [opt.to_dict() for opt in d.options],
                    "requires_client_signature": True,
                }
            )
        for act in acceptance_acts:
            decisions_requiring_signature.append(
                {
                    "decision_id": f"sig_{act['act_id']}",
                    "decision_type": "ACCEPTANCE_ACT_SIGN_OFF",
                    "title": act["title"],
                    "department": act["department"],
                    "summary": (
                        f"Подписание акта приёмки и утверждение расходов {act['planned_expenses']:,.2f}"
                    ),
                    "requires_client_signature": True,
                }
            )

        summary_id = f"sum_{clean_period.replace('-', '')}_{uuid.uuid4().hex[:8]}"
        narrative = (
            f"Ежемесячная сводка Общего CEO за {clean_period} для компании '{clean_id}': "
            f"охвачено отделов — {len(connected_departments)} ({', '.join(connected_departments)}), "
            f"сформировано актов приёмки — {len(acceptance_acts)}, "
            f"выявлено межотдельных расхождений (DisputeCard) — {len(disputes_serialized)}, "
            f"решений на подпись клиенту — {len(decisions_requiring_signature)}."
        )
        now = _utc_now_iso()
        artifact_filename = f"monthly_executive_summary_{clean_period}.json"

        summary_obj = MonthlyExecutiveSummary(
            summary_id=summary_id,
            company_id=clean_id,
            period=clean_period,
            active_mode=company["current_mode"],
            is_demo=exec_ctx.is_demo,
            execution_context=exec_ctx.to_dict(),
            updated_profile_facts=updated_profile_facts,
            department_reports=department_reports,
            acceptance_acts=acceptance_acts,
            disputes=disputes_serialized,
            decisions_requiring_signature=decisions_requiring_signature,
            executive_narrative=narrative,
            artifact_filename=artifact_filename,
            created_at=now,
        )

        self.instance_manager.save_artifact(
            clean_id,
            artifact_filename,
            summary_obj.to_dict(),
            artifact_type="monthly_executive_summary",
            is_demo=exec_ctx.is_demo,
            metadata={
                "period": clean_period,
                "summary_id": summary_id,
                "disputes_count": len(disputes_serialized),
            },
        )

        with self.instance_manager.connect_db(clean_id, must_exist=True) as conn:
            conn.execute(
                """
                INSERT INTO monthly_cycles (cycle_id, period, is_demo, summary_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    summary_id,
                    clean_period,
                    1 if exec_ctx.is_demo else 0,
                    json.dumps(summary_obj.to_dict(), ensure_ascii=False),
                    now,
                ),
            )
            conn.commit()

        return summary_obj


def calculate_subscription_quote(
    mode: str = "D",
    departments: Sequence[str] | None = None,
    billing_months: int = 1,
    use_client_key: bool = True,
    promo_code: str | None = None,
) -> dict[str, Any]:
    canonical_mode = normalize_mode(mode)
    if billing_months < 1 or billing_months > 36:
        raise ValueError("billing_months must be between 1 and 36.")

    selected_departments = (
        normalize_departments(departments)
        if departments is not None
        else list(BAIAS_MODES[canonical_mode]["default_departments"])
    )

    mode_base_monthly = float(BAIAS_MODES[canonical_mode]["base_monthly_price_usd"])
    departments_monthly = sum(
        DEPARTMENT_MONTHLY_PRICES_USD[d] for d in selected_departments
    )
    gross_monthly = round(mode_base_monthly + departments_monthly, 2)
    gross_total = round(gross_monthly * billing_months, 2)

    discounts_applied: list[dict[str, Any]] = []
    total_discount_rate = 0.0

    if len(selected_departments) == len(VALID_DEPARTMENTS):
        bundle_rate = 0.15
        total_discount_rate += bundle_rate
        discounts_applied.append(
            {
                "code": "FULL_SUITE_4_DEPTS",
                "description": "Скидка 15% за подключение всех 4 отделов компании",
                "rate": bundle_rate,
            }
        )
    elif len(selected_departments) >= 3:
        bundle_rate = 0.10
        total_discount_rate += bundle_rate
        discounts_applied.append(
            {
                "code": "BUNDLE_3_DEPTS",
                "description": "Скидка 10% за пакет из 3 отделов",
                "rate": bundle_rate,
            }
        )

    if billing_months >= 12:
        term_rate = 0.20
        total_discount_rate += term_rate
        discounts_applied.append(
            {
                "code": "ANNUAL_PREPAY_20",
                "description": "Годовая подписка (-20%)",
                "rate": term_rate,
            }
        )
    elif billing_months >= 6:
        term_rate = 0.10
        total_discount_rate += term_rate
        discounts_applied.append(
            {
                "code": "SEMIANNUAL_PREPAY_10",
                "description": "Полугодовая подписка (-10%)",
                "rate": term_rate,
            }
        )
    elif billing_months >= 3:
        term_rate = 0.05
        total_discount_rate += term_rate
        discounts_applied.append(
            {
                "code": "QUARTERLY_PREPAY_5",
                "description": "Квартальная подписка (-5%)",
                "rate": term_rate,
            }
        )

    if use_client_key:
        byok_rate = 0.05
        total_discount_rate += byok_rate
        discounts_applied.append(
            {
                "code": "BYOK_CLIENT_KEY_5",
                "description": "Скидка 5% за использование собственного ключа модели (BYOK)",
                "rate": byok_rate,
            }
        )

    if promo_code and promo_code.strip().upper() in {"STARTUP10", "BAIAS10", "FOUNDER10"}:
        promo_rate = 0.10
        total_discount_rate += promo_rate
        discounts_applied.append(
            {
                "code": promo_code.strip().upper(),
                "description": "Промо-скидка основателя (-10%)",
                "rate": promo_rate,
            }
        )

    effective_discount_rate = round(min(total_discount_rate, 0.40), 4)
    discount_amount_usd = round(gross_total * effective_discount_rate, 2)
    final_total_usd = round(gross_total - discount_amount_usd, 2)
    effective_monthly_usd = round(final_total_usd / billing_months, 2)

    return {
        "mode": canonical_mode,
        "mode_title": BAIAS_MODES[canonical_mode]["title"],
        "departments": selected_departments,
        "billing_months": billing_months,
        "use_client_key": use_client_key,
        "currency": "USD",
        "mode_base_monthly_usd": mode_base_monthly,
        "departments_monthly_usd": round(departments_monthly, 2),
        "gross_monthly_usd": gross_monthly,
        "gross_total_usd": gross_total,
        "discount_rate": effective_discount_rate,
        "discount_percent": round(effective_discount_rate * 100.0, 2),
        "discount_amount_usd": discount_amount_usd,
        "final_total_usd": final_total_usd,
        "effective_monthly_usd": effective_monthly_usd,
        "discounts_applied": discounts_applied,
    }


class CreateCompanyRequest(BaseModel):
    company_id: str = Field(..., description="Уникальный идентификатор компании")
    name: str | None = Field(default=None, description="Название компании")
    mode: str = Field(default="A", description="Начальный режим работы (A, B, C, D)")
    connected_departments: list[str] | None = Field(
        default=None, description="Список подключённых отделов"
    )
    initial_facts: dict[str, Any] | None = Field(
        default=None, description="Начальные подтверждённые факты профиля"
    )
    demo_quota_limit: int = Field(default=5, ge=1, le=1000)


class SwitchModeRequest(BaseModel):
    mode: str = Field(..., description="Новый режим работы (A, B, C, D)")
    reason: str = Field(default="client_switch", description="Причина переключения")
    connected_departments: list[str] | None = Field(default=None)


class BindKeyRequest(BaseModel):
    provider: str = Field(default="openrouter", description="Провайдер LLM API")
    raw_key: str = Field(..., description="Сырой API-ключ клиента (сохраняется только зашифрованным)")
    label: str = Field(default="default", description="Метка ключа")


class EnqueueTaskRequest(BaseModel):
    title: str = Field(..., description="Краткий заголовок задачи")
    verbatim_text: str = Field(..., description="Дословная постановка задачи от клиента")
    target_departments: list[str] = Field(
        ..., description="Целевые отделы (1 — одиночная, >1 — совместная с ведущим первым)"
    )
    created_by: str = Field(default="client", description="Автор задачи")
    source_mode: str | None = Field(default=None, description="Код режима-источника")
    priority: str = Field(default="normal", description="Приоритет задачи")
    metadata: dict[str, Any] | None = Field(default=None)


class RunAssistantCycleRequest(BaseModel):
    period: str = Field(default="2026-10", description="Расчётный месяц в формате YYYY-MM")
    statement: dict[str, Any] | None = Field(
        default=None, description="Данные банковской выписки и лимитов месяца"
    )
    facts: dict[str, Any] | None = Field(
        default=None, description="Обновлённые факты профиля компании"
    )
    departments: dict[str, dict[str, Any]] | None = Field(
        default=None, description="Входные плановые метрики и расходы по отделам"
    )


class PricingQuoteRequest(BaseModel):
    mode: str = Field(default="D", description="Код режима (A, B, C, D)")
    departments: list[str] | None = Field(
        default=None, description="Список подключаемых отделов"
    )
    billing_months: int = Field(default=1, ge=1, le=36, description="Период оплаты в месяцах")
    use_client_key: bool = Field(
        default=True, description="Используется ли собственный API-ключ клиента (BYOK)"
    )
    promo_code: str | None = Field(default=None, description="Промокод")


def create_baias_router(
    root_dir: str | Path,
    platform_secret: str | bytes | None = None,
) -> APIRouter:
    """Создаёт FastAPI `APIRouter`, совместимый с `webapp.py` из `ADC v0.5.0`."""
    router = APIRouter(prefix="/api/baias", tags=["baias"])

    instance_manager = CompanyInstanceManager(root_dir)
    key_vault = ClientKeyVault(instance_manager, platform_secret=platform_secret)
    task_queue = CompanyTaskQueue(instance_manager, key_vault=key_vault)
    ceo = CompanyCEO(instance_manager, key_vault=key_vault, task_queue=task_queue)
    assistant_cycle = MonthlyAssistantCycle(
        instance_manager, key_vault=key_vault, task_queue=task_queue, ceo=ceo
    )

    router.instance_manager = instance_manager  # type: ignore[attr-defined]
    router.key_vault = key_vault  # type: ignore[attr-defined]
    router.task_queue = task_queue  # type: ignore[attr-defined]
    router.ceo = ceo  # type: ignore[attr-defined]
    router.assistant_cycle = assistant_cycle  # type: ignore[attr-defined]

    def _handle_domain_error(exc: Exception) -> HTTPException:
        if isinstance(exc, PathTraversalError):
            return HTTPException(status_code=400, detail=str(exc))
        if isinstance(exc, CompanyNotFoundError):
            return HTTPException(status_code=404, detail=str(exc))
        if isinstance(exc, KeyError):
            return HTTPException(status_code=404, detail=str(exc))
        if isinstance(exc, PermissionError):
            return HTTPException(status_code=403, detail=str(exc))
        if isinstance(exc, ValueError):
            return HTTPException(status_code=422, detail=str(exc))
        return HTTPException(status_code=500, detail=str(exc))

    @router.get("/modes")
    def list_modes() -> dict[str, Any]:
        return {
            "modes": [BAIAS_MODES[k] for k in ("A", "B", "C", "D")],
            "count": 4,
            "departments_catalog": list(VALID_DEPARTMENTS),
        }

    @router.get("/companies")
    def list_companies_endpoint() -> dict[str, Any]:
        items = instance_manager.list_companies()
        return {"companies": items, "count": len(items)}

    @router.post("/tools/privacy-scrub")
    def privacy_scrub_endpoint(payload: dict[str, Any]) -> dict[str, Any]:
        from .quality_and_privacy import PIIScrubber
        raw_text = str(payload.get("text") or "")
        scrubber = PIIScrubber()
        result = scrubber.scrub(raw_text)
        return {
            "original_length": len(raw_text),
            "scrubbed_text": result.scrubbed_text,
            "redacted_count": len(result.token_map),
            "tokens": list(result.token_map.keys()),
        }

    @router.post("/companies", status_code=201)
    def create_company_endpoint(req: CreateCompanyRequest) -> dict[str, Any]:
        try:
            company = instance_manager.create_company(
                company_id=req.company_id,
                name=req.name,
                mode=req.mode,
                connected_departments=req.connected_departments,
                initial_facts=req.initial_facts,
                demo_quota_limit=req.demo_quota_limit,
            )
            exec_ctx = key_vault.resolve_execution_context(req.company_id)
            return {
                "company": company,
                "execution_context": exec_ctx.to_dict(),
                "facts": instance_manager.get_facts(req.company_id),
            }
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    @router.get("/companies/{company_id}")
    def get_company_endpoint(company_id: str) -> dict[str, Any]:
        try:
            company = instance_manager.get_company(company_id)
            exec_ctx = key_vault.resolve_execution_context(company_id)
            return {
                "company": company,
                "execution_context": exec_ctx.to_dict(),
                "facts": instance_manager.get_facts(company_id),
                "artifacts": instance_manager.list_artifacts(company_id),
            }
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    @router.post("/companies/{company_id}/mode")
    def switch_company_mode_endpoint(
        company_id: str, req: SwitchModeRequest
    ) -> dict[str, Any]:
        try:
            company = instance_manager.switch_mode(
                company_id=company_id,
                new_mode=req.mode,
                reason=req.reason,
                connected_departments=req.connected_departments,
            )
            return {
                "company": company,
                "facts": instance_manager.get_facts(company_id),
                "artifacts": instance_manager.list_artifacts(company_id),
                "tasks": task_queue.list_tasks(company_id),
                "keys": key_vault.list_masked_keys(company_id),
            }
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    @router.post("/companies/{company_id}/keys", status_code=201)
    def bind_company_key_endpoint(
        company_id: str, req: BindKeyRequest
    ) -> dict[str, Any]:
        try:
            key_info = key_vault.store_key(
                company_id=company_id,
                provider=req.provider,
                raw_key=req.raw_key,
                label=req.label,
            )
            exec_ctx = key_vault.resolve_execution_context(
                company_id, provider=req.provider
            )
            return {
                "key": key_info,
                "execution_context": exec_ctx.to_dict(),
            }
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    @router.get("/companies/{company_id}/keys")
    def get_company_keys_endpoint(
        company_id: str, provider: str | None = Query(default=None)
    ) -> dict[str, Any]:
        try:
            masked_key = key_vault.get_masked_key(company_id, provider=provider)
            keys = key_vault.list_masked_keys(company_id)
            exec_ctx = key_vault.resolve_execution_context(
                company_id, provider=provider
            )
            return {
                "company_id": company_id,
                "masked_key": masked_key,
                "keys": keys,
                "execution_context": exec_ctx.to_dict(),
            }
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    @router.post("/companies/{company_id}/tasks", status_code=201)
    def enqueue_company_task_endpoint(
        company_id: str, req: EnqueueTaskRequest
    ) -> dict[str, Any]:
        try:
            task = task_queue.enqueue_task(
                company_id=company_id,
                title=req.title,
                verbatim_text=req.verbatim_text,
                target_departments=req.target_departments,
                created_by=req.created_by,
                source_mode=req.source_mode,
                priority=req.priority,
                metadata=req.metadata,
            )
            return {"task": task}
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    @router.get("/companies/{company_id}/tasks")
    def list_company_tasks_endpoint(
        company_id: str,
        status: str | None = Query(default=None),
        department: str | None = Query(default=None),
    ) -> dict[str, Any]:
        try:
            tasks = task_queue.list_tasks(
                company_id=company_id, status=status, department=department
            )
            return {
                "company_id": company_id,
                "count": len(tasks),
                "tasks": tasks,
            }
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    @router.post("/companies/{company_id}/assistant-cycle")
    def run_assistant_cycle_endpoint(
        company_id: str, req: RunAssistantCycleRequest
    ) -> dict[str, Any]:
        try:
            monthly_payload = {
                "statement": req.statement or {},
                "facts": req.facts or {},
                "departments": req.departments or {},
            }
            summary = assistant_cycle.run_cycle(
                company_id=company_id,
                period=req.period,
                monthly_input=monthly_payload,
            )
            return summary.to_dict()
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    @router.post("/pricing/quote")
    def pricing_quote_endpoint(req: PricingQuoteRequest) -> dict[str, Any]:
        try:
            return calculate_subscription_quote(
                mode=req.mode,
                departments=req.departments,
                billing_months=req.billing_months,
                use_client_key=req.use_client_key,
                promo_code=req.promo_code,
            )
        except Exception as exc:
            raise _handle_domain_error(exc) from exc

    return router
