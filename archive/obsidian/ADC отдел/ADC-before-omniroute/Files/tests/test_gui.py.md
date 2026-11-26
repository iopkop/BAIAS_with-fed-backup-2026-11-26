---
project: "ADC-before-omniroute"
file: "tests/test_gui.py"
lang: "python"
size: 19961
lines: 395
mtime: "2026-10-29T20:53:07.000Z"
sha256: e09a5527375acb83
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_gui.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_gui.py`

```python
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from ai_dev_company.config import Settings
from ai_dev_company.db import Database
from ai_dev_company.webapp import MAX_UPLOAD_BYTES, create_app

ENV_KEYS = [
    "OPENROUTER_API_KEY", "ADC_OPENROUTER_ENABLED", "ADC_OPENROUTER_BASE_URL", "ADC_MODEL_ROUTES_JSON",
    "ADC_OPENCODE_ENABLED", "ADC_OPENCODE_COMMAND", "ADC_OPENCODE_MODE", "ADC_OPENCODE_IMAGE",
    "ADC_OPENCODE_MODEL", "ADC_OPENCODE_TIMEOUT_SECONDS", "ADC_MONTHLY_BUDGET_USD", "ADC_DAILY_BUDGET_USD",
    "ADC_BUDGET_WARN_PERCENT", "ADC_BUDGET_PAUSE_PERCENT", "ADC_MAX_PARALLEL_AGENTS", "ADC_MAX_REQUEST_TOKENS",
    "ADC_DATA_DIR", "ADC_WORKSPACE_DIR", "ADC_GUI_PASSWORD", "ADC_GUI_USERNAME", "ADC_GUI_HOST",
]


@pytest.fixture

def gui(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ADC_DATA_DIR", str(tmp_path / ".adc-data"))
    monkeypatch.setenv("ADC_WORKSPACE_DIR", str(tmp_path / "workspace"))
    app = create_app(host="127.0.0.1")
    with TestClient(app) as client:
        yield client, tmp_path


def _make_text_pdf(path: Path, text: str = "A small text-layer PDF for ADC GUI integration testing.") -> bytes:
    out = path
    pdf = canvas.Canvas(str(out))
    pdf.drawString(72, 720, text)
    pdf.save()
    return out.read_bytes()


def _create_project(client: TestClient, name: str = "gui-test-project") -> str:
    response = client.post("/api/projects", data={"name": name, "brief": "Создать небольшое API для списка заметок с SQLite, тестами и документацией."})
    assert response.status_code == 201, response.text
    return response.json()["project_id"]


def test_gui_home_and_static_assets_are_served(gui):
    client, _ = gui
    response = client.get("/")
    assert response.status_code == 200
    assert "AI Dev Company" in response.text
    assert client.get("/static/app.css").status_code == 200
    assert client.get("/static/app.js").status_code == 200
    assert response.headers.get("x-frame-options") == "DENY"


def test_dashboard_uses_real_empty_database_and_does_not_fake_connections(gui):
    client, _ = gui
    response = client.get("/api/dashboard")
    assert response.status_code == 200
    data = response.json()
    assert data["projects"] == []
    assert data["system"]["openrouter"]["state"] == "not_configured"
    assert data["system"]["opencode"]["available"] is False
    assert data["budget"]["monthly_spent_usd"] == 0


def test_create_project_and_state_persist_after_reopen(gui):
    client, tmp_path = gui
    project_id = _create_project(client)
    detail = client.get(f"/api/projects/{project_id}").json()
    assert detail["project"]["id"] == project_id
    assert detail["workflow"]["brief_text"].startswith("Создать небольшое API")
    workspace = Path(detail["project"]["workspace"])
    assert workspace.exists() and (workspace / ".git").exists()
    assert (workspace / "input" / "brief.md").read_text(encoding="utf-8").startswith("Создать небольшое API")
    again = client.get("/api/projects").json()["projects"]
    assert any(project["id"] == project_id for project in again)


def test_upload_text_document_is_sanitized_and_extracted(gui):
    client, _ = gui
    response = client.post("/api/projects", data={"name": "upload-text", "brief": ""},
                           files={"uploaded": ("../../evil/name.md", b"# Required\n\nBuild API with tests.", "text/markdown")})
    assert response.status_code == 201, response.text
    result = response.json()
    assert result["upload"]["status"] == "extracted"
    detail = client.get(f"/api/projects/{result['project_id']}").json()
    assert detail["workflow"]["uploaded_file_name"] == "name.md"
    assert "Build API with tests" in detail["workflow"]["extracted_text"]


def test_upload_text_layer_pdf_extracts_real_text(gui, tmp_path):
    client, _ = gui
    pdf = _make_text_pdf(tmp_path / "spec.pdf", "Acceptance criterion: API returns JSON and persists notes. The service must include reliable error handling and repeatable automated acceptance tests.")
    response = client.post("/api/projects", data={"name": "pdf-text-test", "brief": ""},
                           files={"uploaded": ("spec.pdf", pdf, "application/pdf")})
    assert response.status_code == 201, response.text
    payload = response.json()
    detail = client.get(f"/api/projects/{payload['project_id']}").json()
    assert detail["workflow"]["upload_status"] == "extracted"
    assert "Acceptance criterion" in detail["workflow"]["extracted_text"]


def test_scanned_or_corrupted_pdf_is_marked_not_silently_accepted_as_text(gui):
    client, _ = gui
    response = client.post("/api/projects", data={"name": "broken-pdf-test", "brief": ""},
                           files={"uploaded": ("scan.pdf", b"%PDF-1.7\nnot really a valid PDF document\n%%EOF", "application/pdf")})
    assert response.status_code == 201, response.text
    detail = client.get(f"/api/projects/{response.json()['project_id']}").json()
    assert detail["workflow"]["upload_status"] == "error"
    assert detail["workflow"]["upload_error"]
    assert not detail["workflow"]["extracted_text"]


def test_upload_rejects_unsupported_extension(gui):
    client, _ = gui
    response = client.post("/api/projects", data={"name": "bad-file", "brief": ""},
                           files={"uploaded": ("script.sh", b"echo danger", "text/plain")})
    assert response.status_code == 415


def test_upload_rejects_fake_pdf_signature(gui):
    client, _ = gui
    response = client.post("/api/projects", data={"name": "fake-pdf", "brief": ""},
                           files={"uploaded": ("spec.pdf", b"not a pdf", "application/pdf")})
    assert response.status_code == 415


def test_upload_rejects_over_limit_file(gui):
    client, _ = gui
    response = client.post("/api/projects", data={"name": "large-file", "brief": ""},
                           files={"uploaded": ("large.md", b"x" * (MAX_UPLOAD_BYTES + 1), "text/markdown")})
    assert response.status_code == 413


def test_create_project_requires_brief_or_file(gui):
    client, _ = gui
    response = client.post("/api/projects", data={"name": "empty-project", "brief": "  "})
    assert response.status_code == 422


def test_no_openrouter_means_analysis_fails_safely_without_external_call(gui):
    client, _ = gui
    project_id = _create_project(client, "no-api-key")
    response = client.post(f"/api/projects/{project_id}/analyze", json={})
    assert response.status_code == 202
    # A missing key produces a fast local error in the worker; no provider call can be sent.
    import time
    for _ in range(30):
        details = client.get(f"/api/projects/{project_id}").json()["workflow"]
        if details["plan_status"] == "error":
            break
        time.sleep(0.05)
    assert details["plan_status"] == "error"
    assert "не настроен" in details["last_error"].lower()


def test_settings_do_not_return_api_key_and_save_permissions_0600(gui):
    client, tmp_path = gui
    response = client.put("/api/settings", json={"monthly_budget_usd": 42, "daily_budget_usd": 3.5,
                                                "workspace_dir": str(tmp_path / "new-workspace")})
    assert response.status_code == 200, response.text
    assert client.get("/api/settings").json()["monthly_budget_usd"] == 42
    env = tmp_path / ".env"
    assert env.exists()
    assert stat.S_IMODE(env.stat().st_mode) == 0o600
    assert "OPENROUTER_API_KEY" not in env.read_text(encoding="utf-8")


def test_settings_reject_relative_workspace_path(gui):
    client, _ = gui
    response = client.put("/api/settings", json={"workspace_dir": "../outside"})
    assert response.status_code == 422


def test_settings_rejects_invalid_budgets_and_modes(gui):
    client, _ = gui
    assert client.put("/api/settings", json={"monthly_budget_usd": -1}).status_code == 422
    assert client.put("/api/settings", json={"opencode_mode": "shell-everything"}).status_code == 422


def test_settings_expose_existing_role_routes_without_flattening_them(gui, monkeypatch):
    client, _ = gui
    routes = {"default": ["vendor/cheap"], "ceo": ["vendor/planner"],
              "developer": ["vendor/coder", "vendor/coder-backup"]}
    monkeypatch.setenv("ADC_MODEL_ROUTES_JSON", json.dumps(routes))
    settings = client.get("/api/settings").json()
    assert settings["model_routes"] == routes
    assert settings["selected_model"] == ""


def test_settings_save_role_routes_separately_from_opencode_model(gui, monkeypatch):
    client, tmp_path = gui
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-openrouter-secret")
    monkeypatch.setenv("ADC_OPENROUTER_ENABLED", "true")

    class JSONResponse:
        def __init__(self, value): self.value = json.dumps(value).encode("utf-8")
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def read(self, n=-1): return self.value[:n]

    catalog = {"data": [
        {"id": "vendor/coder", "name": "Coder", "pricing": {"prompt": "0.000001", "completion": "0.000002"},
         "supported_parameters": ["tools"]},
        {"id": "vendor/planner", "name": "Planner", "pricing": {"prompt": "0.000001", "completion": "0.000002"},
         "supported_parameters": ["temperature"]},
    ]}
    def fake_urlopen(req, timeout=60):
        if req.full_url.endswith("/key"):
            return JSONResponse({"data": {"label": "test"}})
        return JSONResponse(catalog)
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    routes = {"default": ["vendor/planner"], "ceo": ["vendor/planner"],
              "developer": ["vendor/coder"], "reviewer": ["vendor/planner"]}
    response = client.put("/api/settings", json={"api_key": "test-openrouter-secret",
        "model_id": "vendor/coder", "model_routes_json": json.dumps(routes)})
    assert response.status_code == 200, response.text
    current = client.get("/api/settings").json()
    assert current["selected_model"] == "vendor/coder"
    assert current["model_routes"] == routes
    saved = (tmp_path / ".env").read_text(encoding="utf-8")
    assert '"developer":["vendor/coder"]' in saved
    assert "test-openrouter-secret" in saved


def test_openrouter_test_endpoint_does_not_call_network_when_key_is_missing(gui):
    client, _ = gui
    response = client.post("/api/settings/test", json={})
    assert response.status_code == 409
    assert "не настроен" in response.json()["detail"].lower()


def test_remote_bind_requires_password(monkeypatch):
    monkeypatch.delenv("ADC_GUI_PASSWORD", raising=False)
    from ai_dev_company.webapp import create_app as make_app
    with pytest.raises(RuntimeError, match="ADC_GUI_PASSWORD"):
        make_app(host="0.0.0.0")


def test_http_basic_auth_is_enforced_when_configured(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ADC_DATA_DIR", str(tmp_path / ".adc-data"))
    monkeypatch.setenv("ADC_WORKSPACE_DIR", str(tmp_path / "workspace"))
    monkeypatch.setenv("ADC_GUI_PASSWORD", "a-long-test-password")
    monkeypatch.setenv("ADC_GUI_USERNAME", "operator")
    with TestClient(create_app(host="127.0.0.1")) as client:
        assert client.get("/api/health").status_code == 401
        assert client.get("/api/health", auth=("wrong", "a-long-test-password")).status_code == 401
        assert client.get("/api/health", auth=("operator", "a-long-test-password")).status_code == 200


def test_plan_approval_persists_tasks_and_individual_risk_gates(gui):
    client, tmp_path = gui
    project_id = _create_project(client, "approve-plan-test")
    settings = Settings.from_env()
    db = Database(settings.data_dir / "adc.sqlite3")
    raw_plan = {
        "summary": "Собрать небольшой API, тесты и инструкцию.",
        "model": "mock/model",
        "cost_usd": 0.012,
        "tasks": [
            {"title": "Спроектировать API", "description": "Определить контракт JSON API.", "role": "architect", "risk": "low", "depends_on": [], "acceptance_criteria": ["Контракт описан."]},
            {"title": "Реализовать API", "description": "Создать API и хранение SQLite.", "role": "developer", "risk": "low", "depends_on": [0], "acceptance_criteria": ["API выполняет операции CRUD."]},
            {"title": "Проверить реализацию", "description": "Добавить тесты API.", "role": "test_engineer", "risk": "medium", "depends_on": [1], "acceptance_criteria": ["Автотесты запускаются."]},
        ],
    }
    with db.connect() as conn:
        conn.execute("UPDATE gui_project_state SET plan_json=?,plan_summary=?,plan_model=?,plan_cost_usd=?,plan_status='pending_review' WHERE project_id=?",
                     (json.dumps(raw_plan, ensure_ascii=False), raw_plan["summary"], raw_plan["model"], raw_plan["cost_usd"], project_id))
    response = client.post(f"/api/projects/{project_id}/approve-plan", json={"by": "test-operator"})
    assert response.status_code == 200, response.text
    assert response.json()["tasks_created"] == 3
    detail = client.get(f"/api/projects/{project_id}").json()
    assert detail["workflow"]["plan_status"] == "approved"
    assert len(detail["tasks"]) == 3
    medium_task = next(task for task in detail["tasks"] if task["title"] == "Проверить реализацию")
    assert any(a["status"] == "pending" and a["task_id"] == medium_task["id"] for a in detail["approvals"])
    implement_task = next(task for task in detail["tasks"] if task["title"] == "Реализовать API")
    architecture_task = next(task for task in detail["tasks"] if task["title"] == "Спроектировать API")
    assert implement_task["depends_on"] == [architecture_task["id"]]


def test_edit_requirements_resets_unapproved_plan_only(gui):
    client, tmp_path = gui
    project_id = _create_project(client, "edit-req")
    settings = Settings.from_env()
    db = Database(settings.data_dir / "adc.sqlite3")
    with db.connect() as conn:
        conn.execute("UPDATE gui_project_state SET requirements_text=?,plan_json=?,plan_status='pending_review' WHERE project_id=?",
                     ("Old requirements", json.dumps({"summary": "old", "tasks": []}), project_id))
    response = client.put(f"/api/projects/{project_id}/requirements", json={"requirements_text": "# Обновлённое ТЗ\n\n## Требования\n- API\n## Тестирование\n- pytest"})
    assert response.status_code == 200, response.text
    state = client.get(f"/api/projects/{project_id}").json()["workflow"]
    assert state["plan_status"] == "requirements_draft"
    assert state["plan"] is None


def test_edit_requirements_is_blocked_after_tasks_exist(gui):
    client, _ = gui
    project_id = _create_project(client, "immutable-history")
    settings = Settings.from_env()
    db = Database(settings.data_dir / "adc.sqlite3")
    with db.connect() as conn:
        conn.execute("INSERT INTO tasks(id,project_id,title,description,role,status,risk) VALUES('task1',?,'Task','Desc','developer','planned','low')", (project_id,))
    response = client.put(f"/api/projects/{project_id}/requirements", json={"requirements_text": "new spec"})
    assert response.status_code == 409


def test_approve_plan_rejects_malformed_plan(gui):
    client, _ = gui
    project_id = _create_project(client, "malformed-plan")
    settings = Settings.from_env()
    db = Database(settings.data_dir / "adc.sqlite3")
    with db.connect() as conn:
        conn.execute("UPDATE gui_project_state SET plan_json=?,plan_status='pending_review' WHERE project_id=?",
                     (json.dumps({"summary": "bad", "tasks": []}), project_id))
    response = client.post(f"/api/projects/{project_id}/approve-plan", json={"by": "operator"})
    assert response.status_code == 400
    assert client.get(f"/api/projects/{project_id}").json()["tasks"] == []


def test_task_execution_is_not_faked_when_opencode_is_unavailable(gui):
    client, _ = gui
    project_id = _create_project(client, "no-opencode")
    settings = Settings.from_env()
    db = Database(settings.data_dir / "adc.sqlite3")
    raw_plan = {"summary": "Valid plan", "model": "mock/model", "cost_usd": 0.0, "tasks": [
        {"title": "Architecture", "description": "Define system", "role": "architect", "risk": "low", "depends_on": [], "acceptance_criteria": ["Spec defined"]},
        {"title": "Code", "description": "Implement files", "role": "developer", "risk": "low", "depends_on": [0], "acceptance_criteria": ["Code exists"]},
        {"title": "Tests", "description": "Test files", "role": "test_engineer", "risk": "low", "depends_on": [1], "acceptance_criteria": ["Tests pass"]},
    ]}
    with db.connect() as conn:
        conn.execute("UPDATE gui_project_state SET plan_json=?,plan_status='pending_review' WHERE project_id=?", (json.dumps(raw_plan), project_id))
    assert client.post(f"/api/projects/{project_id}/approve-plan", json={"by": "operator"}).status_code == 200
    response = client.post(f"/api/projects/{project_id}/run", json={})
    assert response.status_code == 503
    detail = client.get(f"/api/projects/{project_id}").json()
    assert all(task["status"] == "planned" for task in detail["tasks"])


def test_download_route_rejects_path_traversal_and_secret_files(gui):
    client, _ = gui
    project_id = _create_project(client, "file-security")
    assert client.get(f"/api/projects/{project_id}/files/../../.env").status_code == 404
    assert client.get(f"/api/projects/{project_id}/files/.env").status_code == 404


def test_connection_status_never_returns_secret_fields(gui):
    client, _ = gui
    payload = client.get("/api/settings").json()
    assert "OPENROUTER_API_KEY" not in json.dumps(payload)
    assert "api_key" not in payload


def test_gui_state_is_marked_interrupted_after_server_restart(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for key in ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("ADC_DATA_DIR", str(tmp_path / ".adc-data"))
    monkeypatch.setenv("ADC_WORKSPACE_DIR", str(tmp_path / "workspace"))
    with TestClient(create_app(host="127.0.0.1")) as first:
        project_id = _create_project(first, "restart-test")
        settings = Settings.from_env()
        db = Database(settings.data_dir / "adc.sqlite3")
        with db.connect() as conn:
            conn.execute("UPDATE gui_project_state SET run_status='running',current_action='OpenCode runs' WHERE project_id=?", (project_id,))
    with TestClient(create_app(host="127.0.0.1")) as second:
        state = second.get(f"/api/projects/{project_id}").json()["workflow"]
        assert state["run_status"] == "interrupted"
        assert "завершился" in state["last_error"].lower()


def test_stop_request_only_sets_cooperative_flag(gui):
    client, tmp_path = gui
    project_id = _create_project(client, "stop-test")
    settings = Settings.from_env()
    db = Database(settings.data_dir / "adc.sqlite3")
    with db.connect() as conn:
        conn.execute("UPDATE gui_project_state SET run_status='running' WHERE project_id=?", (project_id,))
    response = client.post(f"/api/projects/{project_id}/stop", json={})
    assert response.status_code == 202
    with db.connect() as conn:
        row = conn.execute("SELECT stop_requested FROM gui_project_state WHERE project_id=?", (project_id,)).fetchone()
    assert row["stop_requested"] == 1
    assert "принудительно" in response.json()["message"].lower()
```
