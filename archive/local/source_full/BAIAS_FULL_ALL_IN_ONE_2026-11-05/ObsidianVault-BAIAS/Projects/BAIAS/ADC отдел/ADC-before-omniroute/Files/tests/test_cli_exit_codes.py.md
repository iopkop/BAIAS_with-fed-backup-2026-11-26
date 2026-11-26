---
project: "ADC-before-omniroute"
file: "tests/test_cli_exit_codes.py"
lang: "python"
size: 7752
lines: 162
mtime: "2026-10-29T20:54:31.000Z"
sha256: 82c19231b6aec834
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_cli_exit_codes.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_cli_exit_codes.py`

```python
import json
import os
import subprocess
import sys
from pathlib import Path


def test_module_cli_propagates_nonzero_doctor_exit_status_when_not_configured(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    for key in ("OPENROUTER_API_KEY", "ADC_OPENROUTER_ENABLED", "ADC_OPENCODE_ENABLED",
                "ADC_MODEL_ROUTES_JSON", "ADC_OPENCODE_MODEL"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(root / "src")
    # Keep the doctor result independent of Docker installed on the test host.
    env["PATH"] = ""
    env["ADC_DATA_DIR"] = str(tmp_path / "data")
    env["ADC_WORKSPACE_DIR"] = str(tmp_path / "workspace")
    result = subprocess.run([sys.executable, "-m", "ai_dev_company.cli", "doctor", "--no-network"],
                            cwd=tmp_path, env=env, text=True, capture_output=True, check=False, timeout=25)
    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["ready"] is False
    assert any(item["check"] == "docker_cli" and item["ok"] is False for item in payload["checks"])
    api_check = next(item for item in payload["checks"] if item["check"] == "openrouter_api")
    assert api_check["ok"] is None
    assert "skipped" in api_check["detail"]


def test_doctor_keeps_key_valid_when_model_catalog_fails(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from ai_dev_company.cli import _doctor

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    settings = SimpleNamespace(
        workspace_dir=workspace,
        openrouter_enabled=True,
        openrouter_api_key="never-print-this-secret",
        model_routes_json='{"ceo":["vendor/model"],"default":["vendor/model"]}',
        opencode_enabled=True,
        opencode_model="openrouter/vendor/model",
        opencode_image="test-image",
    )
    class FakeRouter:
        def validate_api_key(self):
            return {"valid": True, "label": "test"}
        def available_models(self):
            raise RuntimeError("catalogue service unavailable")
    orchestrator = SimpleNamespace(opencode=SimpleNamespace(available=lambda: True))
    captured = {}
    monkeypatch.setattr("ai_dev_company.cli._json", lambda value: captured.update(value))
    monkeypatch.setattr("ai_dev_company.cli.shutil.which", lambda name: "/usr/bin/git" if name == "git" else None)

    result = _doctor(settings, FakeRouter(), orchestrator, no_network=False)
    assert result == 1
    checks = {item["check"]: item for item in captured["checks"]}
    assert checks["openrouter_api_key_valid"]["ok"] is True
    assert checks["openrouter_api"]["ok"] is False
    assert checks["configured_models"]["ok"] is False
    assert captured["ready"] is False
    assert "never-print-this-secret" not in repr(captured)


def test_model_selector_excludes_nonfinite_or_negative_prices():
    from ai_dev_company.cli import _eligible_coding_models
    rows = [
        {"id": "valid", "prompt_price_per_token": "0.000001", "completion_price_per_token": "0.000002", "supports_tools": True},
        {"id": "nan", "prompt_price_per_token": "nan", "completion_price_per_token": "0.000002", "supports_tools": True},
        {"id": "infinite", "prompt_price_per_token": "0.000001", "completion_price_per_token": "inf", "supports_tools": True},
        {"id": "negative", "prompt_price_per_token": "-0.000001", "completion_price_per_token": "0.000002", "supports_tools": True},
    ]
    assert [row["id"] for row in _eligible_coding_models(rows)] == ["valid"]


def test_doctor_rejects_catalogue_models_without_valid_prices(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from ai_dev_company.cli import _doctor

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    settings = SimpleNamespace(
        workspace_dir=workspace,
        openrouter_enabled=True,
        openrouter_api_key="test-secret",
        model_routes_json='{"ceo":["vendor/model"],"default":["vendor/model"]}',
        opencode_enabled=True,
        opencode_model="openrouter/vendor/model",
        opencode_image="test-image",
    )

    class FakeRouter:
        def validate_api_key(self):
            return {"valid": True}
        def available_models(self):
            return [{"id": "vendor/model", "prompt_price_per_token": "nan",
                     "completion_price_per_token": "0.00001", "supports_tools": True}]

    orchestrator = SimpleNamespace(opencode=SimpleNamespace(available=lambda: True))
    captured = {}
    monkeypatch.setattr("ai_dev_company.cli._json", lambda value: captured.update(value))
    monkeypatch.setattr("ai_dev_company.cli.shutil.which", lambda name: "/usr/bin/git" if name == "git" else "/usr/bin/docker")

    result = _doctor(settings, FakeRouter(), orchestrator, no_network=False)
    checks = {item["check"]: item for item in captured["checks"]}
    assert result == 1
    assert checks["configured_models_priced"]["ok"] is False
    assert captured["ready"] is False
    assert "test-secret" not in repr(captured)


def test_develop_brief_without_key_fails_closed_without_creating_project(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    for key in ("OPENROUTER_API_KEY", "ADC_OPENROUTER_ENABLED", "ADC_OPENCODE_ENABLED",
                "ADC_MODEL_ROUTES_JSON", "ADC_OPENCODE_MODEL"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(root / "src")
    env["ADC_DATA_DIR"] = str(tmp_path / "data")
    env["ADC_WORKSPACE_DIR"] = str(tmp_path / "workspace")
    result = subprocess.run([sys.executable, "-m", "ai_dev_company.cli", "develop", "--name", "no-key-project",
                             "--brief", "Build a local notes API"], cwd=tmp_path, env=env,
                            text=True, capture_output=True, check=False, timeout=25)
    assert result.returncode == 2
    assert "adc setup" in result.stderr
    assert not (tmp_path / "workspace" / "no-key-project").exists()
    assert "OPENROUTER_API_KEY" not in result.stdout + result.stderr


def test_spec_generate_without_key_fails_closed_with_actionable_message(tmp_path):
    root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    for key in ("OPENROUTER_API_KEY", "ADC_OPENROUTER_ENABLED", "ADC_OPENCODE_ENABLED",
                "ADC_MODEL_ROUTES_JSON", "ADC_OPENCODE_MODEL"):
        env.pop(key, None)
    env["PYTHONPATH"] = str(root / "src")
    env["ADC_DATA_DIR"] = str(tmp_path / "data")
    env["ADC_WORKSPACE_DIR"] = str(tmp_path / "workspace")
    created = subprocess.run([sys.executable, "-m", "ai_dev_company.cli", "init", "--name", "saved-brief-project"],
                             cwd=tmp_path, env=env, text=True, capture_output=True, check=False, timeout=25)
    assert created.returncode == 0, created.stderr
    result = subprocess.run([sys.executable, "-m", "ai_dev_company.cli", "spec-generate", "saved-brief-project"],
                            cwd=tmp_path, env=env, text=True, capture_output=True, check=False, timeout=25)
    assert result.returncode == 2
    assert "adc setup" in result.stderr
    assert "модель не вызывалась" in result.stderr


def test_setup_preserves_valid_role_routes_and_prunes_stale_templates():
    from ai_dev_company.cli import _setup_role_routes

    routes = _setup_role_routes(
        '{"default":["provider/old"],"ceo":["provider/ceo"],'
        '"project_analyst":["provider/cheap","provider/backup"],'
        '"developer":["provider/model-id"]}',
        "provider/coder", {"provider/ceo", "provider/cheap", "provider/backup", "provider/coder"})
    assert routes == {
        "ceo": ["provider/ceo"],
        "project_analyst": ["provider/cheap", "provider/backup"],
        "default": ["provider/coder"],
    }
```
