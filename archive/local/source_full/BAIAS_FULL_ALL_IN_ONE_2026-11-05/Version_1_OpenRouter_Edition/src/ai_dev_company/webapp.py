"""Minimal Russian web UI for the existing AI Dev Company orchestrator.

The UI is an additional presentation layer. Project state, approvals, budgets, planning,
and code execution continue to use the existing ADC services and SQLite database.
"""
from __future__ import annotations

import hmac
import json
import logging
import math
import os
import re
import shutil
import tempfile
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import quote

try:
    from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
    from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
    from fastapi.security import HTTPBasic, HTTPBasicCredentials
except ImportError as exc:  # pragma: no cover - exercised when optional dependency is absent
    raise RuntimeError("ADC web UI dependencies are missing. Install with: pip install -e '.[gui]'") from exc

from pydantic import BaseModel, Field

from .ai_planner import AICEOPlanner, AIPlan, PlanValidationError, validate_plan
from .approvals import decide_approval
from .budget import BudgetController
from .cli import _create_runtime, _eligible_coding_models, _write_env_settings
from .config import Settings
from .deepseek_direct import DEEPSEEK_BASE_URL, DEEPSEEK_DEFAULT_MODEL, default_deepseek_routes
from .omniroute_free import OMNIROUTE_CEO_MODEL, OMNIROUTE_DEFAULT_MODEL, OMNIROUTE_FREE_MODEL_IDS
from .db import Database
from .recovery import recover_interrupted_work
from .service import CompanyService, slugify
from .specs import SpecExtractionError, extract_spec_text

LOG = logging.getLogger("ai_dev_company.web")
MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_BRIEF_CHARS = 60_000
MAX_EXTRA_REQUIREMENTS_CHARS = 20_000
ALLOWED_UPLOAD_SUFFIXES = {".pdf", ".txt", ".md"}
PROTECTED_PATH_PARTS = {".git", ".adc-worktrees", ".venv", "venv", "node_modules", "__pycache__", "input", "secrets", "credentials"}
SECRET_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".sqlite3", ".db"}

GUI_SCHEMA = """
CREATE TABLE IF NOT EXISTS gui_project_state (
 project_id TEXT PRIMARY KEY,
 brief_text TEXT NOT NULL DEFAULT '',
 supplemental_text TEXT NOT NULL DEFAULT '',
 extracted_text TEXT NOT NULL DEFAULT '',
 uploaded_file_name TEXT,
 uploaded_file_size INTEGER,
 upload_status TEXT NOT NULL DEFAULT 'not_uploaded',
 upload_error TEXT,
 requirements_text TEXT NOT NULL DEFAULT '',
 plan_json TEXT,
 plan_summary TEXT,
 plan_model TEXT,
 spec_model TEXT,
 plan_cost_usd REAL,
 spec_cost_usd REAL,
 plan_status TEXT NOT NULL DEFAULT 'not_started',
 run_status TEXT NOT NULL DEFAULT 'idle',
 current_action TEXT,
 last_error TEXT,
 stop_requested INTEGER NOT NULL DEFAULT 0,
 created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
 FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS gui_system_state (
 key TEXT PRIMARY KEY,
 value_json TEXT NOT NULL,
 updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


def _ensure_schema(db: Database) -> None:
    with db.connect() as conn:
        conn.executescript(GUI_SCHEMA)


def _runtime() -> tuple[Settings, Database, BudgetController, CompanyService, Any, Any]:
    settings = Settings.from_env()
    db, budget, service, router, orchestrator = _create_runtime(settings)
    _ensure_schema(db)
    return settings, db, budget, service, router, orchestrator


def _safe_error(message: Any, limit: int = 1200) -> str:
    """Redact common secret formats before storing an error in persistent UI state."""
    text = str(message or "Unexpected error")
    text = re.sub(r"(?i)((?:openrouter|deepseek)_api_key\s*[=:]\s*)[^\s,;]+", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)(bearer\s+)[A-Za-z0-9._-]+", r"\1[REDACTED]", text)
    text = re.sub(r"sk-or-v1-[A-Za-z0-9]+", "[REDACTED_API_KEY]", text)
    return text[:limit]


def _clean_filename(filename: str | None) -> str:
    raw = str(filename or "uploaded-spec").replace("\\", "/")
    raw = PurePosixPath(raw).name
    raw = re.sub(r"[^\w.() -]+", "_", raw, flags=re.UNICODE).strip(" .")
    raw = raw[:120]
    if not raw or raw in {".", ".."}:
        raw = "uploaded-spec"
    return raw


def _read_row(row) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


def _load_project_state(db: Database, project_id: str) -> dict[str, Any]:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
    if not row:
        raise HTTPException(status_code=404, detail="Проект не найден")
    data = dict(row)
    if data.get("plan_json"):
        try:
            data["plan"] = json.loads(data["plan_json"])
        except json.JSONDecodeError:
            data["plan"] = None
    else:
        data["plan"] = None
    data.pop("plan_json", None)
    return data


def _save_connection_status(db: Database, value: dict[str, Any]) -> None:
    with db.connect() as conn:
        conn.execute(
            "INSERT INTO gui_system_state(key,value_json,updated_at) VALUES('openrouter_check',?,CURRENT_TIMESTAMP) "
            "ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,updated_at=CURRENT_TIMESTAMP",
            (json.dumps(value, ensure_ascii=False, default=str),),
        )


def _connection_status(db: Database) -> dict[str, Any] | None:
    with db.connect() as conn:
        row = conn.execute("SELECT value_json,updated_at FROM gui_system_state WHERE key='openrouter_check'").fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row["value_json"])
    except json.JSONDecodeError:
        return None
    payload["checked_at"] = row["updated_at"]
    return payload


def _project_files(workspace: Path) -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    try:
        root = workspace.resolve(strict=True)
    except OSError:
        return files
    for current, dirnames, filenames in os.walk(root, followlinks=False):
        parent = Path(current)
        dirnames[:] = [name for name in dirnames if name not in PROTECTED_PATH_PARTS and not name.startswith(".")]
        for name in filenames:
            path = parent / name
            relative = path.relative_to(root)
            if any(part in PROTECTED_PATH_PARTS or part.startswith(".") for part in relative.parts):
                continue
            if path.suffix.lower() in SECRET_EXTENSIONS or name.lower() in {".env", "credentials.json", "secrets.json"}:
                continue
            try:
                resolved = path.resolve(strict=True)
                resolved.relative_to(root)
                size = resolved.stat().st_size
            except (OSError, ValueError):
                continue
            if not resolved.is_file() or size > 10 * 1024 * 1024:
                continue
            files.append({"path": relative.as_posix(), "name": name, "size": size,
                          "url": f"/api/projects/{quote(workspace.name)}/files/{quote(relative.as_posix(), safe='/')}"})
            if len(files) >= 100:
                return files
    return sorted(files, key=lambda item: item["path"].lower())


def _project_summary(db: Database, project: dict[str, Any]) -> dict[str, Any]:
    state = db.connect()
    with state as conn:
        gui = conn.execute("SELECT plan_status,run_status,current_action,last_error,updated_at FROM gui_project_state WHERE project_id=?",
                           (project["id"],)).fetchone()
        counts = conn.execute("SELECT status,COUNT(*) AS n FROM tasks WHERE project_id=? GROUP BY status", (project["id"],)).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project["id"],)).fetchone()[0]
    status = dict(gui) if gui else {}
    status["task_counts"] = {row["status"]: row["n"] for row in counts}
    status["task_total"] = total
    return {**project, **status}


def _begin_worker(app: FastAPI, key: str, target, *args) -> None:
    with app.state.worker_lock:
        active = app.state.workers.get(key)
        if active and active.is_alive():
            raise HTTPException(status_code=409, detail="Для этого проекта уже выполняется фоновая операция")
        worker = threading.Thread(target=target, args=args, name=f"adc-gui-{key[:32]}", daemon=True)
        app.state.workers[key] = worker
        worker.start()


def _update_gui_state(db: Database, project_id: str, **fields) -> None:
    allowed = {
        "brief_text", "supplemental_text", "extracted_text", "uploaded_file_name", "uploaded_file_size",
        "upload_status", "upload_error", "requirements_text", "plan_json", "plan_summary", "plan_model",
        "spec_model", "plan_cost_usd", "spec_cost_usd", "plan_status", "run_status", "current_action",
        "last_error", "stop_requested",
    }
    updates = {key: value for key, value in fields.items() if key in allowed}
    if not updates:
        return
    updates["updated_at"] = datetime.now(timezone.utc).isoformat()
    assignments = ",".join(f"{key}=?" for key in updates)
    params = []
    for value in updates.values():
        params.append(value)
    params.append(project_id)
    with db.connect() as conn:
        cur = conn.execute(f"UPDATE gui_project_state SET {assignments} WHERE project_id=?", params)
        if cur.rowcount != 1:
            raise ValueError("Project GUI state was not found")


def _read_workflow_input(db: Database, project_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    with db.connect() as conn:
        project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        gui = conn.execute("SELECT * FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
    if not project or not gui:
        raise ValueError("Project not found")
    return dict(project), dict(gui)


def _plan_json(plan: AIPlan) -> dict[str, Any]:
    return {
        "summary": plan.summary,
        "model": plan.model,
        "cost_usd": plan.cost_usd,
        "tasks": [
            {"title": t.title, "description": t.description, "role": t.role, "risk": t.risk,
             "depends_on": list(t.depends_on), "acceptance_criteria": list(t.acceptance_criteria),
             "model_id": t.model_id, "model_reason": t.model_reason}
            for t in plan.tasks
        ],
    }


def _analysis_worker(project_id: str, app: FastAPI) -> None:
    settings, db, _, service, router, _ = _runtime()
    try:
        project, state = _read_workflow_input(db, project_id)
        if not settings.openrouter_enabled or not settings.openrouter_api_key:
            raise RuntimeError("OpenRouter не настроен. Откройте Настройки и сохраните API-ключ.")
        brief = str(state.get("brief_text") or "").strip()
        extracted = str(state.get("extracted_text") or "").strip()
        additional = str(state.get("supplemental_text") or "").strip()
        source_parts = []
        if brief:
            source_parts.append("Описание проекта пользователя:\n" + brief)
        if extracted:
            source_parts.append("Извлечённый текст загруженного документа:\n" + extracted)
        if additional:
            source_parts.append("Дополнительные требования пользователя:\n" + additional)
        combined = "\n\n---\n\n".join(source_parts).strip()
        if not combined:
            raise RuntimeError("Нет текста для анализа. Введите описание или загрузите PDF/TXT/Markdown с текстовым слоем.")
        if len(combined) > MAX_BRIEF_CHARS:
            raise RuntimeError(f"Общий объём текста превышает {MAX_BRIEF_CHARS} символов. Сократите описание или документ.")
        planner = AICEOPlanner(router)
        _update_gui_state(db, project_id, current_action="AI CEO формирует техническое задание", last_error=None)
        generated = planner.generate_specification(project_id=project_id, project_name=project["name"], brief_text=combined)
        workspace = Path(project["workspace"]).resolve()
        input_dir = workspace / "input"
        input_dir.mkdir(parents=True, exist_ok=True)
        generated_path = input_dir / "requirements.generated.md"
        generated_path.write_text(generated.text.rstrip() + "\n", encoding="utf-8")
        _update_gui_state(db, project_id, current_action="AI CEO строит план задач и зависимости",
                          requirements_text=generated.text, spec_model=generated.model, spec_cost_usd=generated.cost_usd)
        plan = planner.plan(project_id=project_id, project_name=project["name"], spec_text=generated.text)
        plan_value = _plan_json(plan)
        with db.connect() as conn:
            conn.execute("UPDATE projects SET spec_path=?,status='plan_review' WHERE id=?", (str(generated_path), project_id))
        _update_gui_state(db, project_id, plan_json=json.dumps(plan_value, ensure_ascii=False),
                          plan_summary=plan.summary, plan_model=plan.model, plan_cost_usd=plan.cost_usd,
                          plan_status="pending_review", run_status="idle", current_action=None, last_error=None)
        db.event(project_id, "info", "gui_plan_ready", "AI CEO prepared requirements and a reviewable plan",
                 {"task_count": len(plan.tasks), "spec_model": generated.model, "plan_model": plan.model,
                  "spec_cost_usd": generated.cost_usd, "plan_cost_usd": plan.cost_usd})
    except Exception as exc:
        message = _safe_error(exc)
        try:
            db.event(project_id, "error", "gui_analysis_failed", message)
            _update_gui_state(db, project_id, plan_status="error", current_action=None, last_error=message)
        except Exception:
            LOG.exception("Failed to persist analysis error for project %s", project_id)


def _plan_worker(project_id: str, app: FastAPI) -> None:
    settings, db, _, _, router, _ = _runtime()
    try:
        project, state = _read_workflow_input(db, project_id)
        if not settings.openrouter_enabled or not settings.openrouter_api_key:
            raise RuntimeError("OpenRouter не настроен. Откройте Настройки и сохраните API-ключ.")
        spec = str(state.get("requirements_text") or "").strip()
        if not spec:
            raise RuntimeError("Сначала сохраните или сгенерируйте техническое задание.")
        plan = AICEOPlanner(router).plan(project_id=project_id, project_name=project["name"], spec_text=spec)
        plan_value = _plan_json(plan)
        _update_gui_state(db, project_id, plan_json=json.dumps(plan_value, ensure_ascii=False),
                          plan_summary=plan.summary, plan_model=plan.model, plan_cost_usd=plan.cost_usd,
                          plan_status="pending_review", current_action=None, last_error=None)
        db.event(project_id, "info", "gui_plan_rebuilt", "AI CEO rebuilt a plan from edited requirements",
                 {"task_count": len(plan.tasks), "plan_model": plan.model, "plan_cost_usd": plan.cost_usd})
    except Exception as exc:
        message = _safe_error(exc)
        try:
            db.event(project_id, "error", "gui_plan_failed", message)
            _update_gui_state(db, project_id, plan_status="error", current_action=None, last_error=message)
        except Exception:
            LOG.exception("Failed to persist planning error for project %s", project_id)


def _run_worker(project_id: str, app: FastAPI) -> None:
    settings, db, _, _, _, orchestrator = _runtime()
    try:
        _update_gui_state(db, project_id, run_status="running",
                          current_action="OpenCode выполняет задачи по утверждённому плану", last_error=None)
        db.event(project_id, "info", "gui_run_started", "GUI requested execution of approved ready tasks")
        with db.connect() as conn:
            failed_count = conn.execute(
                "SELECT COUNT(*) FROM tasks WHERE project_id=? AND status='failed'", (project_id,)
            ).fetchone()[0]
        stop_callback = lambda: _stop_was_requested(db, project_id)
        if settings.max_parallel_agents > 1 and not failed_count:
            # Parallel execution is only used while tasks are still planned. If there are
            # failed tasks, use the sequential runner so it can apply its bounded retry flow.
            results = orchestrator.run_parallel_ready(
                project_id,
                reserve_usd=settings.opencode_reserve_usd,
                max_tasks=50,
                max_workers=settings.max_parallel_agents,
                max_retries=1,
                should_stop=stop_callback,
            )
        else:
            results = orchestrator.run_ready(
                project_id,
                reserve_usd=settings.opencode_reserve_usd,
                max_tasks=50,
                max_retries=1,
                should_stop=stop_callback,
            )
        with db.connect() as conn:
            tasks = conn.execute("SELECT status,COUNT(*) AS n FROM tasks WHERE project_id=? GROUP BY status", (project_id,)).fetchall()
            pending = conn.execute("SELECT COUNT(*) FROM approvals WHERE project_id=? AND status='pending'", (project_id,)).fetchone()[0]
            gui = conn.execute("SELECT stop_requested FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
        counts = {row["status"]: row["n"] for row in tasks}
        stop = bool(gui and gui["stop_requested"])
        if stop:
            run_status, message = "stopped", "Остановка запрошена; новые задачи не запускаются."
        elif counts.get("failed", 0) or any(result.get("status") in {"failed", "blocked_or_failed"} for result in results):
            run_status, message = "failed", "Выполнение остановлено после ошибки задачи. Проверьте журнал и результаты."
        elif counts.get("planned", 0) or pending:
            run_status, message = "waiting_approval", "Остались задачи, заблокированные согласованиями или зависимостями."
        elif counts.get("running", 0):
            run_status, message = "interrupted", "В базе остались задачи со статусом running; требуется проверка восстановления."
        else:
            run_status, message = "completed", "Все задачи проекта завершены. Проверьте результаты и тесты."
        _update_gui_state(db, project_id, run_status=run_status, current_action=None,
                          last_error=message if run_status in {"failed", "interrupted"} else None)
        db.event(project_id, "warning" if run_status in {"failed", "interrupted"} else "info",
                 "gui_run_finished", message, {"run_status": run_status, "results_count": len(results), "task_counts": counts})
    except Exception as exc:
        message = _safe_error(exc)
        try:
            _update_gui_state(db, project_id, run_status="failed", current_action=None, last_error=message)
            db.event(project_id, "error", "gui_run_failed", message)
        except Exception:
            LOG.exception("Failed to persist execution error for project %s", project_id)


def _stop_was_requested(db: Database, project_id: str) -> bool:
    with db.connect() as conn:
        row = conn.execute("SELECT stop_requested FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
    return bool(row and row["stop_requested"])


class SettingsUpdate(BaseModel):
    api_key: str | None = Field(default=None, max_length=500)
    router_provider: str | None = Field(default=None, max_length=32)
    base_url: str | None = Field(default=None, max_length=500)
    free_only: bool | None = None
    model_id: str | None = Field(default=None, max_length=300)
    model_routes_json: str | None = Field(default=None, max_length=12000)
    monthly_budget_usd: float | None = None
    daily_budget_usd: float | None = None
    opencode_command: str | None = Field(default=None, max_length=300)
    opencode_mode: str | None = None
    opencode_enabled: bool | None = None
    opencode_timeout_seconds: int | None = None
    workspace_dir: str | None = Field(default=None, max_length=1000)
    max_parallel_agents: int | None = None


def _is_loopback_host(host: str) -> bool:
    return host.lower() in {"localhost", "127.0.0.1", "::1"}


def create_app(*, host: str | None = None) -> FastAPI:
    configured_host = host or os.getenv("ADC_GUI_HOST", "127.0.0.1")
    if not _is_loopback_host(configured_host) and not os.getenv("ADC_GUI_PASSWORD"):
        raise RuntimeError("Для сетевого доступа задайте ADC_GUI_PASSWORD; GUI не будет запускаться без пароля.")

    security = HTTPBasic(auto_error=False)

    def access_guard(request: Request, credentials: HTTPBasicCredentials | None = Depends(security)):
        password = os.getenv("ADC_GUI_PASSWORD", "")
        if password:
            username_ok = credentials is not None and hmac.compare_digest(credentials.username, os.getenv("ADC_GUI_USERNAME", "adc"))
            password_ok = credentials is not None and hmac.compare_digest(credentials.password, password)
            if not (username_ok and password_ok):
                from fastapi import HTTPException
                raise HTTPException(status_code=401, detail="Требуется авторизация ADC GUI",
                                    headers={"WWW-Authenticate": "Basic realm=\"ADC GUI\""})
        if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
            origin = request.headers.get("origin")
            if origin:
                expected = f"{request.url.scheme}://{request.url.netloc}"
                if not hmac.compare_digest(origin.rstrip("/"), expected.rstrip("/")):
                    raise HTTPException(status_code=403, detail="Cross-origin запрос отклонён")

    def _recover_interrupted_gui_state() -> None:
        try:
            _, db, *_ = _runtime()
            with db.connect() as conn:
                conn.execute("UPDATE gui_project_state SET run_status='interrupted',current_action=NULL,last_error='Процесс ADC завершился до фиксации результата; проверьте процессы и восстановите состояние вручную.' WHERE run_status='running'")
                conn.execute("UPDATE gui_project_state SET plan_status='error',current_action=NULL,last_error='Анализ был прерван перезапуском приложения; запустите анализ повторно.' WHERE plan_status='analyzing'")
        except Exception:
            LOG.exception("ADC GUI startup recovery scan failed")

    def _join_active_workers(target_app: FastAPI) -> None:
        with target_app.state.worker_lock:
            workers = list(target_app.state.workers.values())
        for worker in workers:
            if worker.is_alive():
                worker.join(timeout=5)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        _recover_interrupted_gui_state()
        try:
            yield
        finally:
            _join_active_workers(app)

    _recover_interrupted_gui_state()

    app = FastAPI(title="AI Dev Company", version="0.5.0", docs_url=None, redoc_url=None,
                  dependencies=[Depends(access_guard)], lifespan=lifespan)
    app.state.worker_lock = threading.Lock()
    app.state.workers = {}
    from .company_ceo_and_api import create_baias_router
    _baias_settings = Settings.from_env()
    app.include_router(create_baias_router(_baias_settings.data_dir / "baias"))

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        return response

    @app.get("/", response_class=HTMLResponse, include_in_schema=False)
    def index():
        index_path = Path(__file__).parent / "web" / "index.html"
        return FileResponse(index_path, media_type="text/html; charset=utf-8")

    @app.get("/static/{asset}", include_in_schema=False)
    def static_asset(asset: str):
        if asset not in {"app.css", "app.js"}:
            raise HTTPException(status_code=404, detail="Файл не найден")
        path = Path(__file__).parent / "web" / asset
        return FileResponse(path)

    @app.get("/api/health")
    def api_health():
        try:
            settings, db, budget, _, _, orchestrator = _runtime()
            configured = bool(settings.openrouter_enabled and settings.openrouter_api_key)
            connection = _connection_status(db)
            if not configured:
                openrouter_state = "not_configured"
            elif connection and connection.get("ok") is True:
                openrouter_state = "connected"
            elif connection and connection.get("ok") is False:
                openrouter_state = "error"
            else:
                openrouter_state = "not_checked"
            return {"app": "ok", "openrouter": openrouter_state,
                    "openrouter_configured": configured,
                    "opencode_available": bool(orchestrator.opencode.available()),
                    "opencode_enabled": bool(settings.opencode_enabled),
                    "data_dir": str(settings.data_dir), "workspace_dir": str(settings.workspace_dir)}
        except Exception as exc:
            return JSONResponse(status_code=503, content={"app": "error", "detail": _safe_error(exc)})

    @app.get("/api/dashboard")
    def dashboard():
        settings, db, budget, _, _, orchestrator = _runtime()
        with db.connect() as conn:
            projects = [dict(row) for row in conn.execute("SELECT * FROM projects ORDER BY created_at DESC LIMIT 50").fetchall()]
            event_rows = conn.execute("SELECT * FROM events ORDER BY id DESC LIMIT 20").fetchall()
            task_counts = {row["status"]: row["n"] for row in conn.execute("SELECT status,COUNT(*) n FROM tasks GROUP BY status").fetchall()}
        project_items = [_project_summary(db, row) for row in projects]
        events = []
        for row in event_rows:
            item = dict(row)
            try:
                item["details"] = json.loads(item.pop("details_json", "{}"))
            except json.JSONDecodeError:
                item["details"] = {}
                item.pop("details_json", None)
            events.append(item)
        state = _connection_status(db)
        gateway_name = "DeepSeek API" if settings.router_provider == "deepseek" else ("OmniRoute" if settings.router_provider == "omniroute" else "OpenRouter")
        configured = bool(settings.openrouter_enabled and settings.openrouter_api_key)
        if not configured:
            connection = {"state": "not_configured", "label": "Не настроено"}
        elif state and state.get("ok") is True:
            connection = {"state": "connected", "label": "Подключение проверено", "checked_at": state.get("checked_at"),
                          "models_count": state.get("models_count")}
        elif state and state.get("ok") is False:
            connection = {"state": "error", "label": "Последняя проверка завершилась ошибкой", "checked_at": state.get("checked_at"),
                          "error": state.get("error")}
        else:
            connection = {"state": "not_checked", "label": "Не проверено"}
        connection["provider"] = settings.router_provider
        connection["provider_label"] = gateway_name
        connection["free_only"] = settings.free_only
        try:
            budget_state = budget.status()
            budget_value = {"monthly_spent_usd": budget_state.spent_usd,
                            "monthly_budget_usd": budget_state.budget_usd,
                            "monthly_percent": budget_state.percent,
                            "daily_spent_usd": budget_state.daily_spent_usd,
                            "daily_budget_usd": budget_state.daily_budget_usd,
                            "reserved_monthly_usd": budget_state.reserved_usd,
                            "reserved_daily_usd": budget_state.daily_reserved_usd,
                            "daily_percent": budget_state.daily_percent,
                            "can_start": budget_state.can_start_new_task}
        except Exception:
            budget_value = None
        return {"system": {"app": "ready", "openrouter": connection,
                            "opencode": {"available": bool(orchestrator.opencode.available()),
                                          "enabled": bool(settings.opencode_enabled),
                                          "label": "Доступен" if orchestrator.opencode.available() else ("Включён, но недоступен" if settings.opencode_enabled else "Не настроен")}},
                "projects": project_items, "task_counts": task_counts, "events": events,
                "budget": budget_value}

    @app.get("/api/projects")
    def projects_list():
        _, db, *_ = _runtime()
        with db.connect() as conn:
            rows = [dict(row) for row in conn.execute("SELECT * FROM projects ORDER BY created_at DESC LIMIT 100").fetchall()]
        return {"projects": [_project_summary(db, row) for row in rows]}

    @app.post("/api/projects", status_code=201)
    async def create_project(
        name: str = Form(..., min_length=1, max_length=100),
        brief: str = Form(default="", max_length=MAX_BRIEF_CHARS),
        supplemental: str = Form(default="", max_length=MAX_EXTRA_REQUIREMENTS_CHARS),
        uploaded: UploadFile | None = File(default=None),
    ):
        name = name.strip()
        brief = brief.strip()
        supplemental = supplemental.strip()
        if not name:
            raise HTTPException(status_code=422, detail="Укажите название проекта")
        if not brief and not uploaded:
            raise HTTPException(status_code=422, detail="Введите описание проекта или прикрепите PDF/TXT/Markdown")
        if len(brief) > MAX_BRIEF_CHARS or len(supplemental) > MAX_EXTRA_REQUIREMENTS_CHARS:
            raise HTTPException(status_code=413, detail="Текст превышает допустимый размер")
        settings, db, _, service, _, _ = _runtime()
        temp_dir = None
        temp_path = None
        safe_name = None
        raw_data = b""
        extracted = ""
        upload_status = "not_uploaded"
        upload_error = None
        if uploaded:
            safe_name = _clean_filename(uploaded.filename)
            suffix = Path(safe_name).suffix.lower()
            if suffix not in ALLOWED_UPLOAD_SUFFIXES:
                raise HTTPException(status_code=415, detail="Поддерживаются только файлы PDF, TXT и Markdown")
            raw_data = await uploaded.read(MAX_UPLOAD_BYTES + 1)
            if len(raw_data) > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="Максимальный размер файла — 20 МБ")
            if not raw_data:
                raise HTTPException(status_code=422, detail="Загруженный файл пуст")
            if suffix == ".pdf" and not raw_data.lstrip().startswith(b"%PDF-"):
                raise HTTPException(status_code=415, detail="Файл с расширением PDF не имеет сигнатуры PDF")
            if suffix in {".txt", ".md"}:
                try:
                    extracted = raw_data.decode("utf-8-sig").strip()
                except UnicodeDecodeError:
                    raise HTTPException(status_code=415, detail="TXT/Markdown должен быть сохранён в UTF-8") from None
                if not extracted:
                    upload_status, upload_error = "error", "В файле нет текста."
                else:
                    upload_status = "extracted"
            temp_dir = tempfile.mkdtemp(prefix="adc-gui-upload-")
            temp_path = Path(temp_dir) / safe_name
            temp_path.write_bytes(raw_data)
            try:
                if suffix == ".pdf":
                    extracted = extract_spec_text(temp_path).strip()
                    if len(extracted) > MAX_BRIEF_CHARS:
                        extracted = extracted[:MAX_BRIEF_CHARS]
                        upload_status = "extracted_truncated"
                        upload_error = f"Извлечённый текст ограничен {MAX_BRIEF_CHARS} символами. Таблицы, схемы и изображения не анализируются визуально."
                    else:
                        upload_status = "extracted"
                elif not upload_error:
                    upload_status = "extracted"
            except SpecExtractionError as exc:
                upload_error = _safe_error(exc)
                upload_status = "needs_ocr" if "OCR" in str(exc) or "скан" in str(exc).lower() else "error"
            except Exception as exc:
                upload_error = _safe_error(exc)
                upload_status = "error"
        try:
            project_id = service.init_project(name, temp_path) if temp_path else service.init_project(name)
            with db.connect() as conn:
                project = conn.execute("SELECT workspace FROM projects WHERE id=?", (project_id,)).fetchone()
            workspace = Path(project["workspace"]).resolve()
            input_dir = workspace / "input"
            input_dir.mkdir(parents=True, exist_ok=True)
            brief_file = input_dir / "brief.md"
            if brief:
                brief_file.write_text(brief + "\n", encoding="utf-8")
            elif not extracted and not supplemental:
                pass
            # Preserve the uploaded document as source; when no separate brief exists, use extracted text as the input brief.
            effective_brief = brief
            spec_path = str(brief_file) if brief_file.is_file() else (str(workspace / "input" / safe_name) if safe_name else None)
            with db.connect() as conn:
                conn.execute("UPDATE projects SET spec_path=? WHERE id=?", (spec_path, project_id))
                conn.execute(
                    "INSERT INTO gui_project_state(project_id,brief_text,supplemental_text,extracted_text,uploaded_file_name,uploaded_file_size,upload_status,upload_error,plan_status,run_status) VALUES(?,?,?,?,?,?,?,?, 'not_started','idle')",
                    (project_id, effective_brief if brief or not uploaded else "", supplemental, extracted,
                     safe_name, len(raw_data) if uploaded else None, upload_status, upload_error),
                )
            db.event(project_id, "info", "gui_project_created", "Project created from the web UI",
                     {"upload_status": upload_status, "file_name": safe_name, "file_size": len(raw_data) if uploaded else None})
            return {"project_id": project_id, "name": name, "workspace": str(workspace),
                    "upload": {"file_name": safe_name, "size": len(raw_data) if uploaded else None,
                               "status": upload_status, "error": upload_error,
                               "extracted_characters": len(extracted)},
                    "message": "Проект создан. Следующий шаг — анализ требований AI CEO; он выполнит платные запросы OpenRouter."}
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(status_code=400, detail=_safe_error(exc)) from None
        finally:
            if temp_dir:
                shutil.rmtree(temp_dir, ignore_errors=True)
            if uploaded:
                await uploaded.close()

    @app.get("/api/projects/{project_id}")
    def project_detail(project_id: str):
        _, db, budget, _, _, _ = _runtime()
        with db.connect() as conn:
            project_row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
            task_rows = conn.execute("SELECT * FROM tasks WHERE project_id=? ORDER BY created_at,id", (project_id,)).fetchall()
            approval_rows = conn.execute("SELECT * FROM approvals WHERE project_id=? ORDER BY created_at DESC", (project_id,)).fetchall()
            event_rows = conn.execute("SELECT * FROM events WHERE project_id=? ORDER BY id DESC LIMIT 100", (project_id,)).fetchall()
            runs = conn.execute("SELECT * FROM agent_runs WHERE project_id=? ORDER BY created_at DESC LIMIT 100", (project_id,)).fetchall()
        if not project_row:
            raise HTTPException(status_code=404, detail="Проект не найден")
        project = dict(project_row)
        gui_state = _load_project_state(db, project_id)
        tasks = []
        for raw in task_rows:
            item = dict(raw)
            for field, target in (("depends_on_json", "depends_on"), ("acceptance_criteria_json", "acceptance_criteria")):
                try:
                    item[target] = json.loads(item.pop(field) or "[]")
                except json.JSONDecodeError:
                    item[target] = []
                    item.pop(field, None)
            tasks.append(item)
        events = []
        for raw in event_rows:
            item = dict(raw)
            try:
                item["details"] = json.loads(item.pop("details_json", "{}"))
            except json.JSONDecodeError:
                item["details"] = {}
                item.pop("details_json", None)
            events.append(item)
        workspace = Path(project["workspace"]).resolve()
        try:
            budget_state = budget.status()
            budget_value = {"monthly_spent_usd": budget_state.spent_usd,
                            "monthly_budget_usd": budget_state.budget_usd,
                            "reserved_monthly_usd": budget_state.reserved_usd,
                            "daily_spent_usd": budget_state.daily_spent_usd,
                            "daily_budget_usd": budget_state.daily_budget_usd,
                            "reserved_daily_usd": budget_state.daily_reserved_usd}
        except Exception:
            budget_value = None
        return {"project": project, "workflow": gui_state, "tasks": tasks,
                "approvals": [dict(row) for row in approval_rows], "events": events,
                "agent_runs": [dict(row) for row in runs], "budget": budget_value,
                "files": _project_files(workspace)}

    @app.post("/api/projects/{project_id}/analyze", status_code=202)
    def analyze_project(project_id: str, request: Request):
        _, db, *_ = _runtime()
        with db.connect() as conn:
            exists = conn.execute("SELECT id FROM projects WHERE id=?", (project_id,)).fetchone()
            state = conn.execute("SELECT plan_status,run_status FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
            task_count = conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project_id,)).fetchone()[0]
        if not exists or not state:
            raise HTTPException(status_code=404, detail="Проект не найден")
        if task_count:
            raise HTTPException(status_code=409, detail="У проекта уже есть задачи; существующую историю нельзя перезаписать")
        if state["run_status"] == "running" or state["plan_status"] == "analyzing":
            raise HTTPException(status_code=409, detail="Проект уже обрабатывается")
        _update_gui_state(db, project_id, plan_status="analyzing", current_action="Ожидание AI CEO", last_error=None)
        _begin_worker(request.app, f"analyze:{project_id}", _analysis_worker, project_id, request.app)
        db.event(project_id, "warning", "gui_analysis_started", "AI CEO analysis started; provider calls may incur charges")
        return {"accepted": True, "message": "Анализ запущен в фоне. Обновляйте рабочее пространство для просмотра статуса."}

    @app.put("/api/projects/{project_id}/requirements")
    def save_requirements(project_id: str, payload: dict):
        requirements = str(payload.get("requirements_text") or "").strip()
        if not requirements:
            raise HTTPException(status_code=422, detail="Техническое задание не может быть пустым")
        if len(requirements) > 50_000:
            raise HTTPException(status_code=413, detail="Техническое задание превышает 50 000 символов")
        _, db, *_ = _runtime()
        with db.connect() as conn:
            project = conn.execute("SELECT workspace FROM projects WHERE id=?", (project_id,)).fetchone()
            gui = conn.execute("SELECT plan_status,run_status FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
            task_count = conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project_id,)).fetchone()[0]
        if not project or not gui:
            raise HTTPException(status_code=404, detail="Проект не найден")
        if task_count:
            raise HTTPException(status_code=409, detail="План уже утверждён и задачи созданы. Не изменяйте задним числом историю проекта.")
        if gui["run_status"] == "running" or gui["plan_status"] == "analyzing":
            raise HTTPException(status_code=409, detail="Нельзя редактировать требования во время фоновой операции")
        workspace = Path(project["workspace"]).resolve()
        path = workspace / "input" / "requirements.generated.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(requirements + "\n", encoding="utf-8")
        with db.connect() as conn:
            conn.execute("UPDATE projects SET spec_path=? WHERE id=?", (str(path), project_id))
        _update_gui_state(db, project_id, requirements_text=requirements, plan_json=None, plan_summary=None,
                          plan_model=None, plan_cost_usd=None, plan_status="requirements_draft", last_error=None,
                          current_action=None)
        db.event(project_id, "info", "gui_requirements_edited", "User edited the AI CEO specification; old unapproved plan discarded")
        return {"saved": True, "message": "ТЗ сохранено. Старый черновой план сброшен; постройте новый план перед утверждением."}

    @app.post("/api/projects/{project_id}/plan", status_code=202)
    def rebuild_plan(project_id: str, request: Request):
        _, db, *_ = _runtime()
        with db.connect() as conn:
            gui = conn.execute("SELECT plan_status,run_status,requirements_text FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
            tasks_count = conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project_id,)).fetchone()[0]
        if not gui:
            raise HTTPException(status_code=404, detail="Проект не найден")
        if tasks_count:
            raise HTTPException(status_code=409, detail="Задачи уже созданы; план нельзя перестроить поверх истории")
        if not gui["requirements_text"].strip():
            raise HTTPException(status_code=422, detail="Сначала сгенерируйте или сохраните ТЗ")
        if gui["run_status"] == "running" or gui["plan_status"] == "analyzing":
            raise HTTPException(status_code=409, detail="Проект уже обрабатывается")
        _update_gui_state(db, project_id, plan_status="analyzing", current_action="AI CEO перестраивает план", last_error=None)
        _begin_worker(request.app, f"plan:{project_id}", _plan_worker, project_id, request.app)
        return {"accepted": True, "message": "План перестраивается в фоне."}

    @app.post("/api/projects/{project_id}/approve-plan")
    def approve_plan(project_id: str, payload: dict):
        by = str(payload.get("by") or "operator").strip()[:100]
        if not by:
            raise HTTPException(status_code=422, detail="Укажите, кто утверждает план")
        _, db, _, service, _, _ = _runtime()
        state = _load_project_state(db, project_id)
        if state["plan_status"] != "pending_review" or not state.get("plan"):
            raise HTTPException(status_code=409, detail="Нет плана, ожидающего утверждения")
        with db.connect() as conn:
            project = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
            count = conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project_id,)).fetchone()[0]
        if not project:
            raise HTTPException(status_code=404, detail="Проект не найден")
        if count:
            raise HTTPException(status_code=409, detail="Задачи уже существуют; повторное утверждение запрещено")
        try:
            summary, tasks = validate_plan(state["plan"])
            plan = AIPlan(summary=summary, tasks=tasks, model=str(state.get("plan_model") or state["plan"].get("model") or "unknown"),
                          cost_usd=float(state.get("plan_cost_usd") or state["plan"].get("cost_usd") or 0.0))
            created = service.create_plan_from_ai(project_id, plan)
            _update_gui_state(db, project_id, plan_status="approved", run_status="idle", current_action=None,
                              last_error=None, stop_requested=0)
            db.event(project_id, "warning", "gui_plan_approved", "User approved AI CEO plan", {"by": by, "task_count": len(created)})
            return {"approved": True, "tasks_created": len(created), "tasks": created,
                    "message": "План утверждён. Задачи с риском medium/high/critical требуют отдельного согласования."}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=_safe_error(exc)) from None

    @app.post("/api/projects/{project_id}/run", status_code=202)
    def start_run(project_id: str, request: Request):
        _, db, _, _, _, orchestrator = _runtime()
        with db.connect() as conn:
            gui = conn.execute("SELECT plan_status,run_status FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
            task_count = conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=?", (project_id,)).fetchone()[0]
        if not gui:
            raise HTTPException(status_code=404, detail="Проект не найден")
        if gui["plan_status"] != "approved" or task_count == 0:
            raise HTTPException(status_code=409, detail="Сначала просмотрите и утвердите план")
        if gui["run_status"] == "running":
            raise HTTPException(status_code=409, detail="Проект уже выполняется")
        if not orchestrator.opencode.available():
            raise HTTPException(status_code=503, detail="OpenCode недоступен. Проверьте настройки и Docker в разделе «Настройки».")
        _update_gui_state(db, project_id, run_status="queued", stop_requested=0, current_action="Ожидание фонового исполнителя", last_error=None)
        _begin_worker(request.app, f"run:{project_id}", _run_worker, project_id, request.app)
        return {"accepted": True, "message": "Выполнение запущено в фоне."}

    @app.post("/api/projects/{project_id}/stop", status_code=202)
    def request_stop(project_id: str):
        _, db, *_ = _runtime()
        with db.connect() as conn:
            row = conn.execute("SELECT run_status FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Проект не найден")
        if row["run_status"] not in {"running", "queued"}:
            raise HTTPException(status_code=409, detail="Проект сейчас не выполняется")
        _update_gui_state(db, project_id, stop_requested=1, current_action="Остановка после текущей задачи запрошена")
        db.event(project_id, "warning", "gui_stop_requested", "Stop requested; the current coding task is not forcibly terminated")
        return {"accepted": True, "message": "Остановка запрошена. Текущая задача или уже запущенный параллельный пакет не прерываются принудительно; новые задачи/пакеты запускаться не будут."}

    @app.post("/api/projects/{project_id}/approvals/{approval_id}")
    def approval_decision(project_id: str, approval_id: str, payload: dict):
        approve = payload.get("approve")
        if not isinstance(approve, bool):
            raise HTTPException(status_code=422, detail="Поле approve должно быть true или false")
        by = str(payload.get("by") or "operator").strip()[:100]
        if not by:
            raise HTTPException(status_code=422, detail="Укажите оператора")
        _, db, *_ = _runtime()
        try:
            decide_approval(db, project_id, approval_id, approve, by)
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=_safe_error(exc)) from None
        return {"updated": True, "status": "approved" if approve else "rejected"}

    @app.post("/api/projects/{project_id}/recover")
    def recover_project(project_id: str, payload: dict):
        confirmed = payload.get("confirm") is True
        by = str(payload.get("by") or "").strip()[:100]
        older_than = int(payload.get("older_than_minutes") or 60)
        if not confirmed:
            raise HTTPException(status_code=422, detail="Подтвердите, что все процессы ADC этого проекта остановлены")
        if not by:
            raise HTTPException(status_code=422, detail="Укажите оператора")
        if older_than < 5:
            raise HTTPException(status_code=422, detail="Минимальный возраст задачи для восстановления — 5 минут")
        _, db, *_ = _runtime()
        with db.connect() as conn:
            state = conn.execute("SELECT run_status FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
        if not state:
            raise HTTPException(status_code=404, detail="Проект не найден")
        worker = app.state.workers.get(f"run:{project_id}")
        if worker and worker.is_alive():
            raise HTTPException(status_code=409, detail="Фоновый поток ещё активен; восстановление запрещено")
        try:
            result = recover_interrupted_work(db, project_id, older_than_minutes=older_than, by=by)
            with db.connect() as conn:
                still_running = conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=? AND status='running'", (project_id,)).fetchone()[0]
            if still_running:
                raise HTTPException(status_code=409, detail="Есть running-задачи моложе выбранного порога. Не запускайте повторно; дождитесь завершения или повторите восстановление с корректным порогом после проверки процессов.")
            _update_gui_state(db, project_id, run_status="stopped", current_action=None, stop_requested=0,
                              last_error="Прерванные задачи помечены failed; проверьте неизвестные расходы перед повтором.")
            return {"recovered": True, "result": result,
                    "message": "Состояние восстановлено. Перед повторным запуском проверьте задачи и неизвестные резервы бюджета."}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=_safe_error(exc)) from None

    @app.get("/api/projects/{project_id}/files/{relative_path:path}")
    def download_project_file(project_id: str, relative_path: str):
        _, db, *_ = _runtime()
        with db.connect() as conn:
            row = conn.execute("SELECT workspace FROM projects WHERE id=?", (project_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Проект не найден")
        relative = PurePosixPath(relative_path)
        if relative.is_absolute() or not relative.parts or any(part in {".", ".."} or part.startswith(".") or part in PROTECTED_PATH_PARTS for part in relative.parts):
            raise HTTPException(status_code=404, detail="Файл не найден")
        if Path(relative.name).suffix.lower() in SECRET_EXTENSIONS or relative.name.lower() in {".env", "credentials.json", "secrets.json"}:
            raise HTTPException(status_code=404, detail="Файл не найден")
        root = Path(row["workspace"]).resolve()
        candidate = (root / Path(*relative.parts)).resolve()
        try:
            candidate.relative_to(root)
            if not candidate.is_file() or candidate.stat().st_size > 10 * 1024 * 1024:
                raise ValueError("not a downloadable file")
        except (OSError, ValueError):
            raise HTTPException(status_code=404, detail="Файл не найден") from None
        return FileResponse(candidate, filename=candidate.name)

    @app.get("/api/settings")
    def get_settings():
        settings, db, *_ = _runtime()
        check = _connection_status(db)
        routes = {}
        try:
            parsed = json.loads(settings.model_routes_json or "{}")
            routes = {str(k): v for k, v in parsed.items()} if isinstance(parsed, dict) else {}
        except json.JSONDecodeError:
            routes = {}
        selected = settings.opencode_model.removeprefix("openrouter/") if settings.opencode_model else ""
        return {"openrouter_configured": bool(settings.openrouter_api_key and settings.openrouter_enabled),
                "api_key_masked": "Сохранён (значение скрыто)" if settings.openrouter_api_key else "Не настроен",
                "openrouter_enabled": settings.openrouter_enabled, "openrouter_base_url": settings.openrouter_base_url,
                "router_provider": settings.router_provider, "free_only": settings.free_only,
                "selected_model": selected,
                "model_routes": routes,
                "connection_check": check,
                "monthly_budget_usd": settings.monthly_budget_usd, "daily_budget_usd": settings.daily_budget_usd,
                "opencode_enabled": settings.opencode_enabled, "opencode_command": settings.opencode_command,
                "opencode_mode": settings.opencode_mode, "opencode_timeout_seconds": settings.opencode_timeout_seconds,
                "opencode_image": settings.opencode_image, "workspace_dir": str(settings.workspace_dir),
                "data_dir": str(settings.data_dir), "max_parallel_agents": settings.max_parallel_agents,
                "network_bind": os.getenv("ADC_GUI_HOST", "127.0.0.1"),
                "auth_enabled": bool(os.getenv("ADC_GUI_PASSWORD"))}

    @app.post("/api/settings/test")
    def test_openrouter():
        settings, db, _, _, router, _ = _runtime()
        gateway_name = "DeepSeek API" if settings.router_provider == "deepseek" else ("OmniRoute" if settings.router_provider == "omniroute" else "OpenRouter")
        if not settings.openrouter_enabled or not settings.openrouter_api_key:
            _save_connection_status(db, {"ok": False, "error": f"{gateway_name} не настроен"})
            raise HTTPException(status_code=409, detail=f"{gateway_name} не настроен. Сначала сохраните API-ключ.")
        try:
            key_info = router.validate_api_key()
            models = router.available_models()
            eligible = _eligible_coding_models(models)
            status = {"ok": True, "models_count": len(models), "eligible_coding_models": len(eligible),
                      "key_label": key_info.get("label"), "limit_remaining": key_info.get("limit_remaining")}
            _save_connection_status(db, status)
            message = ("Ключ OmniRoute и каталог проверены; генерация модели не запускалась."
                       if settings.router_provider == "omniroute" else
                       ("Ключ DeepSeek API и модели (deepseek-chat, deepseek-reasoner) проверены успешно."
                        if settings.router_provider == "deepseek" else
                        "Реальный запрос к API OpenRouter выполнен успешно. Кодирование ещё не проверено."))
            return {**status, "message": message}
        except Exception as exc:
            message = _safe_error(exc)
            _save_connection_status(db, {"ok": False, "error": message})
            raise HTTPException(status_code=502, detail=message) from None

    @app.get("/api/settings/models")
    def list_models():
        settings, _, _, _, router, _ = _runtime()
        if not settings.openrouter_enabled or not settings.openrouter_api_key:
            gateway_name = "DeepSeek API" if settings.router_provider == "deepseek" else ("OmniRoute" if settings.router_provider == "omniroute" else "OpenRouter")
            raise HTTPException(status_code=409, detail=f"Сначала сохраните API-ключ {gateway_name}")
        try:
            router.validate_api_key()
            models = _eligible_coding_models(router.available_models())
            return {"models": [{"id": m["id"], "name": m.get("name") or m["id"],
                                "input_per_million": float(m["prompt_price_per_token"]) * 1_000_000,
                                "output_per_million": float(m["completion_price_per_token"]) * 1_000_000,
                                "context_length": m.get("context_length")}
                               for m in models]}
        except Exception as exc:
            raise HTTPException(status_code=502, detail=_safe_error(exc)) from None

    @app.put("/api/settings")
    def update_settings(payload: SettingsUpdate):
        settings, db, _, _, _, _ = _runtime()
        values: dict[str, str] = {}
        provider = (payload.router_provider or settings.router_provider).strip().lower()
        if provider not in {"openrouter", "omniroute", "deepseek"}:
            raise HTTPException(status_code=422, detail="Шлюз должен быть OpenRouter, OmniRoute или DeepSeek")
        free_only = True if provider == "omniroute" else bool(payload.free_only if payload.free_only is not None else settings.free_only)
        if free_only and provider != "omniroute":
            raise HTTPException(status_code=422, detail="Режим без оплаты за запросы доступен только через OmniRoute")
        default_base = DEEPSEEK_BASE_URL if provider == "deepseek" else ("http://127.0.0.1:20128/v1" if provider == "omniroute" else "https://openrouter.ai/api/v1")
        base_url = (payload.base_url or (default_base if provider != settings.router_provider else settings.openrouter_base_url)).strip().rstrip("/")
        parsed_base = __import__("urllib.parse", fromlist=["urlsplit"]).urlsplit(base_url)
        if (parsed_base.scheme not in {"http", "https"} or not parsed_base.netloc or parsed_base.username or
                parsed_base.password or parsed_base.query or parsed_base.fragment):
            raise HTTPException(status_code=422, detail="Адрес шлюза должен быть http(s) URL без логина, пароля и query")
        key = (payload.api_key or "").strip()
        current_key = settings.openrouter_api_key
        chosen_key = key or current_key
        selected_model = (payload.model_id or "").strip()
        if provider == "omniroute" and selected_model and selected_model not in OMNIROUTE_FREE_MODEL_IDS:
            raise HTTPException(status_code=422, detail="В бесплатном режиме разрешены только профили auto/fast, auto/coding и auto/smart")
        catalog: list[dict[str, Any]] | None = None
        if key:
            if any(ch.isspace() for ch in key) or len(key) < 12:
                raise HTTPException(status_code=422, detail="Ключ выглядит некорректно; он не сохранён")
            from dataclasses import replace
            temporary = replace(settings, openrouter_enabled=True, openrouter_api_key=key,
                                openrouter_base_url=base_url, router_provider=provider, free_only=free_only)
            _, _, _, test_router, _ = _create_runtime(temporary)
            try:
                test_router.validate_api_key()
                catalog = test_router.available_models()
            except Exception as exc:
                raise HTTPException(status_code=422, detail="Проверка ключа не прошла: " + _safe_error(exc)) from None
        elif selected_model or payload.model_routes_json is not None or provider != settings.router_provider or base_url != settings.openrouter_base_url:
            if not chosen_key or not settings.openrouter_enabled:
                raise HTTPException(status_code=409, detail="Настройте API-ключ до изменения моделей")
            from dataclasses import replace
            temporary = replace(settings, openrouter_enabled=True, openrouter_api_key=chosen_key,
                                openrouter_base_url=base_url, router_provider=provider, free_only=free_only)
            _, _, _, configured_router, _ = _create_runtime(temporary)
            try:
                catalog = configured_router.available_models()
            except Exception as exc:
                raise HTTPException(status_code=502, detail=_safe_error(exc)) from None
        if key and not selected_model and catalog is not None:
            eligible_for_default = _eligible_coding_models(catalog)
            if not eligible_for_default:
                raise HTTPException(status_code=422, detail="Каталог не содержит моделей с ценой и поддержкой tools; ключ не сохранён.")
            eligible_for_default.sort(key=lambda row: (float(row["prompt_price_per_token"]) * 2000 + float(row["completion_price_per_token"]) * 1000, row["id"]))
            selected_model = eligible_for_default[0]["id"]
        if selected_model:
            if catalog is None:
                from dataclasses import replace
                temporary = replace(settings, openrouter_enabled=True, openrouter_api_key=chosen_key,
                                    openrouter_base_url=base_url, router_provider=provider, free_only=free_only)
                _, _, _, test_router, _ = _create_runtime(temporary)
                try:
                    catalog = test_router.available_models()
                except Exception as exc:
                    raise HTTPException(status_code=502, detail=_safe_error(exc)) from None
            eligible = {row["id"]: row for row in _eligible_coding_models(catalog)}
            if selected_model not in eligible:
                raise HTTPException(status_code=422, detail="Выбранная модель не найдена в каталоге либо не объявляет поддержку tools и цену. Настройки не изменены.")
        routes = None
        if payload.model_routes_json is not None:
            try:
                routes = json.loads(payload.model_routes_json)
            except json.JSONDecodeError:
                raise HTTPException(status_code=422, detail="Маршруты ролей должны быть корректным JSON") from None
            if not isinstance(routes, dict) or len(routes) > 32:
                raise HTTPException(status_code=422, detail="Маршруты должны быть JSON-объектом не более чем с 32 ролями")
            normalized = {}
            catalog_by_id = {row["id"]: row for row in (catalog or [])}
            for role, model_values in routes.items():
                role_name = str(role).strip()
                if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", role_name):
                    raise HTTPException(status_code=422, detail=f"Некорректное имя роли: {role_name[:64]}")
                model_list = [model_values] if isinstance(model_values, str) else model_values
                if (not isinstance(model_list, list) or not 1 <= len(model_list) <= 5 or
                        any(not isinstance(value, str) or not value.strip() or value.strip() != value for value in model_list)):
                    raise HTTPException(status_code=422, detail=f"Для роли {role_name} задайте от 1 до 5 model ID")
                if len(set(model_list)) != len(model_list):
                    raise HTTPException(status_code=422, detail=f"В маршруте роли {role_name} есть повторяющиеся модели")
                for model_value in model_list:
                    if provider == "omniroute" and model_value not in OMNIROUTE_FREE_MODEL_IDS:
                        raise HTTPException(status_code=422, detail="Free-only режим запрещает другие модели OmniRoute")
                    entry = catalog_by_id.get(model_value)
                    try:
                        prompt_price = float(entry["prompt_price_per_token"]) if entry else float("nan")
                        completion_price = float(entry["completion_price_per_token"]) if entry else float("nan")
                    except (TypeError, ValueError):
                        prompt_price = completion_price = float("nan")
                    if not math.isfinite(prompt_price) or not math.isfinite(completion_price) or prompt_price < 0 or completion_price < 0:
                        raise HTTPException(status_code=422, detail=f"Модель {model_value} не найдена в каталоге или не имеет цены")
                normalized[role_name] = model_list
            routes = normalized
        if payload.monthly_budget_usd is not None:
            if not math.isfinite(payload.monthly_budget_usd) or payload.monthly_budget_usd <= 0:
                raise HTTPException(status_code=422, detail="Месячный бюджет должен быть положительным числом")
            values["ADC_MONTHLY_BUDGET_USD"] = str(payload.monthly_budget_usd)
        if payload.daily_budget_usd is not None:
            if not math.isfinite(payload.daily_budget_usd) or payload.daily_budget_usd <= 0:
                raise HTTPException(status_code=422, detail="Дневной бюджет должен быть положительным числом")
            values["ADC_DAILY_BUDGET_USD"] = str(payload.daily_budget_usd)
        if payload.opencode_command is not None:
            command = payload.opencode_command.strip()
            if not command or len(command) > 300 or "\n" in command:
                raise HTTPException(status_code=422, detail="Некорректная команда OpenCode")
            values["ADC_OPENCODE_COMMAND"] = command
        if payload.opencode_mode is not None:
            if payload.opencode_mode not in {"docker", "host"}:
                raise HTTPException(status_code=422, detail="Режим OpenCode должен быть docker или host")
            values["ADC_OPENCODE_MODE"] = payload.opencode_mode
        if payload.opencode_enabled is not None:
            values["ADC_OPENCODE_ENABLED"] = "true" if payload.opencode_enabled else "false"
        if payload.opencode_timeout_seconds is not None:
            if not 30 <= payload.opencode_timeout_seconds <= 7200:
                raise HTTPException(status_code=422, detail="Тайм-аут должен быть от 30 до 7200 секунд")
            values["ADC_OPENCODE_TIMEOUT_SECONDS"] = str(payload.opencode_timeout_seconds)
        if payload.workspace_dir is not None:
            workspace = Path(payload.workspace_dir).expanduser()
            if not workspace.is_absolute():
                raise HTTPException(status_code=422, detail="Рабочая директория должна быть абсолютным путём")
            if any(part == ".." for part in workspace.parts):
                raise HTTPException(status_code=422, detail="Путь не должен содержать '..'")
            values["ADC_WORKSPACE_DIR"] = str(workspace.resolve())
        if payload.max_parallel_agents is not None:
            if not 1 <= payload.max_parallel_agents <= 8:
                raise HTTPException(status_code=422, detail="Число параллельных агентов должно быть от 1 до 8")
            values["ADC_MAX_PARALLEL_AGENTS"] = str(payload.max_parallel_agents)
        if key:
            values["OPENROUTER_API_KEY"] = key
            if provider == "deepseek":
                values["DEEPSEEK_API_KEY"] = key
            values["ADC_OPENROUTER_ENABLED"] = "true"
        if payload.router_provider is not None or provider != settings.router_provider:
            values["ADC_ROUTER_PROVIDER"] = provider
        if payload.base_url is not None or base_url != settings.openrouter_base_url:
            values["ADC_OPENROUTER_BASE_URL"] = base_url
        if payload.free_only is not None or free_only != settings.free_only or provider == "omniroute":
            values["ADC_FREE_ONLY"] = "true" if free_only else "false"
        if routes is not None:
            values["ADC_MODEL_ROUTES_JSON"] = "'" + json.dumps(routes, separators=(",", ":")) + "'"
        elif selected_model:
            # Preserve valid specialist routes, prune stale template/unknown model IDs,
            # and seed default/CEO only when they do not already have a valid route.
            try:
                current_routes = json.loads(settings.model_routes_json or "{}")
            except json.JSONDecodeError:
                current_routes = {}
            if not isinstance(current_routes, dict):
                current_routes = {}
            priced_ids = {row["id"] for row in (catalog or [])
                          if row.get("prompt_price_per_token") is not None and row.get("completion_price_per_token") is not None}
            routes = {}
            for role, model_values in current_routes.items():
                model_list = [model_values] if isinstance(model_values, str) else model_values
                if (isinstance(model_list, list) and model_list and
                        all(isinstance(item, str) and item in priced_ids for item in model_list)):
                    routes[str(role)] = model_list
            routes.setdefault("default", [selected_model])
            routes.setdefault("ceo", routes["default"][:1])
            values["ADC_MODEL_ROUTES_JSON"] = "'" + json.dumps(routes, separators=(",", ":")) + "'"
        if provider == "omniroute":
            selected_model = OMNIROUTE_DEFAULT_MODEL
            if catalog is not None and not OMNIROUTE_FREE_MODEL_IDS.issubset({row["id"] for row in catalog}):
                raise HTTPException(status_code=422, detail="OmniRoute не вернул все безопасные профили; ключ не сохранён")
            values["ADC_MODEL_ROUTES_JSON"] = "'" + json.dumps({"default": [OMNIROUTE_DEFAULT_MODEL], "ceo": [OMNIROUTE_CEO_MODEL]}, separators=(",", ":")) + "'"
        elif provider == "deepseek" and routes is None:
            ds_routes = default_deepseek_routes()
            if selected_model:
                ds_routes["default"] = [selected_model]
            else:
                selected_model = DEEPSEEK_DEFAULT_MODEL
            values["ADC_MODEL_ROUTES_JSON"] = "'" + json.dumps(ds_routes, separators=(",", ":")) + "'"
        if selected_model:
            values["ADC_OPENCODE_MODEL"] = "openrouter/" + selected_model
        if not values:
            return {"saved": True, "message": "Изменений нет."}
        try:
            _write_env_settings(Path.cwd() / ".env", values)
            os.environ.update({k: v.strip("'") if k == "ADC_MODEL_ROUTES_JSON" else v for k, v in values.items()})
        except OSError as exc:
            raise HTTPException(status_code=500, detail="Не удалось безопасно сохранить .env: " + _safe_error(exc)) from None
        _save_connection_status(db, {"ok": None, "message": "Настройки изменены; требуется повторная проверка подключения."})
        db.event(None, "info", "gui_settings_updated", "ADC settings updated through web UI",
                 {"updated_keys": sorted(k for k in values if k not in {"OPENROUTER_API_KEY", "DEEPSEEK_API_KEY"}), "api_key_updated": bool(key)})
        return {"saved": True, "updated": sorted(k for k in values if k not in {"OPENROUTER_API_KEY", "DEEPSEEK_API_KEY"}),
                "api_key_saved": bool(key), "message": "Настройки сохранены в .env с правами 0600. API-ключ не возвращён и не записан в журнал."}

    return app


def main(host: str | None = None, port: int | None = None) -> int:
    try:
        import uvicorn
    except ImportError:
        print("Для GUI установите зависимости: pip install -e '.[gui]'", file=__import__("sys").stderr)
        return 2
    from .config import Settings
    Settings.from_env()  # load .env without printing or exposing secrets
    selected_host = host or os.getenv("ADC_GUI_HOST", "127.0.0.1")
    selected_port = int(port if port is not None else os.getenv("ADC_GUI_PORT", "8765"))
    if not _is_loopback_host(selected_host) and not os.getenv("ADC_GUI_PASSWORD"):
        print("Отказ: для сетевого доступа задайте ADC_GUI_PASSWORD. По умолчанию ADC GUI слушает только 127.0.0.1.", file=__import__("sys").stderr)
        return 2
    try:
        app = create_app(host=selected_host)
        print(f"ADC GUI запускается на http://{selected_host}:{selected_port} (Ctrl+C для остановки)")
        uvicorn.run(app, host=selected_host, port=selected_port, log_level="info", access_log=False)
        return 0
    except Exception as exc:
        print("Не удалось запустить ADC GUI: " + _safe_error(exc), file=__import__("sys").stderr)
        return 1