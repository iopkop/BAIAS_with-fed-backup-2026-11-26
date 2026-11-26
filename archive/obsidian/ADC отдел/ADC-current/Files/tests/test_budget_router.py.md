---
project: "ADC-current"
file: "tests/test_budget_router.py"
lang: "python"
size: 15917
lines: 290
mtime: "2026-10-29T21:46:44.562Z"
sha256: d574a0be9ea930d1
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# tests/test_budget_router.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `tests/test_budget_router.py`

```python
import json

import pytest

from ai_dev_company.budget import BudgetController, BudgetExceeded
from ai_dev_company.db import Database
from ai_dev_company.router import OpenRouterClient, ModelRouterError


class FakeResponse:
    def __init__(self, value):
        self.data = json.dumps(value).encode("utf-8")
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, n=-1):
        return self.data[:n]


def setup_budget(tmp_path, monthly=10, daily=5):
    db = Database(tmp_path / "data.sqlite3")
    from ai_dev_company.service import CompanyService
    project = CompanyService(db, tmp_path / "workspace").init_project("router-test")
    return db, project, BudgetController(db, monthly, 70, 90, daily)


def test_budget_reservation_counts_against_daily_budget(tmp_path):
    db, project, budget = setup_budget(tmp_path)
    budget.reserve(project, 4.4, "test", "first request")
    with pytest.raises(BudgetExceeded, match="daily budget"):
        budget.reserve(project, 0.2, "test", "second request")
    status = budget.status()
    assert status.reserved_usd == pytest.approx(4.4)
    assert status.can_start_new_task
    assert status.daily_percent == pytest.approx(88.0)



def test_budget_blocks_request_exactly_at_pause_threshold(tmp_path):
    db, project, budget = setup_budget(tmp_path, monthly=100, daily=5)
    budget.record(project, 4.4, "test", "prior spend")
    with pytest.raises(BudgetExceeded, match="reach or cross.*daily"):
        budget.reserve(project, 0.1, "test", "would land exactly at 90 percent")
    status = budget.status()
    assert status.can_start_new_task
    assert status.warning
    assert status.daily_percent == pytest.approx(88.0)
    budget.record(project, 0.1, "test", "crossed pause threshold")
    assert not budget.status().can_start_new_task
    assert budget.status().daily_percent == pytest.approx(90.0)

def test_openrouter_uses_live_catalog_and_records_provider_reported_cost(tmp_path, monkeypatch, capsys):
    db, project, budget = setup_budget(tmp_path)
    responses = [
        {"data": [{"id": "vendor/test-model", "name": "Test Model", "pricing": {"prompt": "0.000001", "completion": "0.000002"}, "context_length": 4096}]},
        {"id": "gen-test-1", "model": "vendor/test-model", "choices": [{"message": {"role": "assistant", "content": "review result"}}],
         "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15, "cost": 0.000123}},
    ]
    calls = []
    def fake_urlopen(req, timeout=60):
        calls.append((req.full_url, req.method, req.data))
        return FakeResponse(responses.pop(0))
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = OpenRouterClient(enabled=True, api_key="unit-test-key", base_url="https://openrouter.ai/api/v1",
                              routes_json='{"analyst":["vendor/test-model"]}', budget=budget, max_output_tokens=200)
    reply = client.complete(project_id=project, role="analyst", system_prompt="You are a reviewer", user_prompt="Review this task")
    assert reply.text == "review result"
    assert reply.model == "vendor/test-model"
    assert reply.cost_usd == pytest.approx(0.000123)
    assert reply.billing_source == "provider_reported"
    assert len(calls) == 2
    cost_notice = capsys.readouterr().err
    assert "estimated reservation=$" in cost_notice
    assert "monthly limit=$10.00" in cost_notice
    assert "daily limit=$5.00" in cost_notice
    assert "unit-test-key" not in cost_notice
    body = json.loads(calls[1][2])
    assert body["usage"] == {"include": True}
    with db.connect() as conn:
        row = conn.execute("SELECT amount_usd,purpose FROM spend").fetchone()
        assert row["amount_usd"] == pytest.approx(0.000123)
        assert "provider_reported" in row["purpose"]
        reservation = conn.execute("SELECT status FROM budget_reservations").fetchone()
        assert reservation["status"] == "settled"


def test_openrouter_refuses_unconfigured_route_before_network_call(tmp_path, monkeypatch):
    _, project, budget = setup_budget(tmp_path)
    def no_network(*args, **kwargs):
        raise AssertionError("must not call the API without a configured route")
    monkeypatch.setattr("urllib.request.urlopen", no_network)
    client = OpenRouterClient(enabled=True, api_key="fake", base_url="https://openrouter.ai/api/v1",
                              routes_json="{}", budget=budget)
    with pytest.raises(ModelRouterError, match="No model route"):
        client.complete(project_id=project, role="analyst", system_prompt="s", user_prompt="u")


def test_openrouter_disabled_sends_no_request(tmp_path, monkeypatch):
    _, project, budget = setup_budget(tmp_path)
    def no_network(*args, **kwargs):
        raise AssertionError("disabled client must not call network")
    monkeypatch.setattr("urllib.request.urlopen", no_network)
    client = OpenRouterClient(enabled=False, api_key="", base_url="https://openrouter.ai/api/v1",
                              routes_json='{"default":["vendor/test-model"]}', budget=budget)
    with pytest.raises(ModelRouterError, match="disabled"):
        client.complete(project_id=project, role="default", system_prompt="s", user_prompt="u")


def test_available_models_exposes_tool_calling_capability(monkeypatch, tmp_path):
    _, _, budget = setup_budget(tmp_path)
    rows = [
        {"id": "vendor/coder", "name": "Coder", "pricing": {"prompt": "0.000001", "completion": "0.000002"},
         "supported_parameters": ["tools", "temperature"]},
        {"id": "vendor/chat-only", "name": "Chat only", "pricing": {"prompt": "0.000001", "completion": "0.000002"},
         "supported_parameters": ["temperature"]},
    ]
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=60: FakeResponse({"data": rows}))
    client = OpenRouterClient(enabled=True, api_key="unit-test-key", base_url="https://openrouter.ai/api/v1",
                              routes_json='{"default":["vendor/coder"]}', budget=budget)
    models = {row["id"]: row for row in client.available_models()}
    assert models["vendor/coder"]["supports_tools"] is True
    assert models["vendor/chat-only"]["supports_tools"] is False


def test_coding_model_candidates_are_priced_tool_models_sorted_and_bounded(monkeypatch, tmp_path):
    _, _, budget = setup_budget(tmp_path)
    rows = [
        {"id": "vendor/cheap", "name": "Cheap", "pricing": {"prompt": "0.000001", "completion": "0.000002"},
         "supported_parameters": ["tools"]},
        {"id": "vendor/expensive", "name": "Expensive", "pricing": {"prompt": "0.00001", "completion": "0.00002"},
         "supported_parameters": ["tools"]},
        {"id": "vendor/chat-only", "pricing": {"prompt": "0.000001", "completion": "0.000002"},
         "supported_parameters": []},
        {"id": "vendor/unpriced", "supported_parameters": ["tools"]},
    ]
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=60: FakeResponse({"data": rows}))
    client = OpenRouterClient(enabled=True, api_key="unit-test-key", base_url="https://openrouter.ai/api/v1",
                              routes_json="{}", budget=budget)
    candidates = client.coding_model_candidates(limit=16)
    assert [row["id"] for row in candidates] == ["vendor/cheap", "vendor/expensive"]


def test_router_review_cost_cap_prevents_provider_call_and_reservation(monkeypatch, tmp_path):
    db, project, budget = setup_budget(tmp_path)
    calls = []
    def fake_urlopen(req, timeout=60):
        calls.append(req.full_url)
        return FakeResponse({"data": [{"id": "vendor/model", "pricing": {"prompt": "0.001", "completion": "0.002"}}]})
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = OpenRouterClient(enabled=True, api_key="unit-test-key", base_url="https://openrouter.ai/api/v1",
                              routes_json='{"reviewer":["vendor/model"]}', budget=budget,
                              max_output_tokens=500)
    with pytest.raises(ModelRouterError, match="exceeds the review cap"):
        client.complete(project_id=project, role="reviewer", system_prompt="s", user_prompt="u",
                        max_tokens=500, max_cost_usd=0.0001)
    assert calls == ["https://openrouter.ai/api/v1/models"]
    assert budget.reservations(status="all") == []


def test_api_key_validation_uses_authenticated_key_endpoint_and_redacts_key(monkeypatch, tmp_path):
    _, _, budget = setup_budget(tmp_path)
    calls = []

    def fake_urlopen(req, timeout=60):
        calls.append((req.full_url, req.get_header("Authorization")))
        return FakeResponse({"data": {"label": "unit-test-key", "limit_remaining": 12.5, "limit_reset": "monthly"}})

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = OpenRouterClient(enabled=True, api_key="do-not-print-this-key", base_url="https://openrouter.ai/api/v1",
                              routes_json='{"default":["vendor/test-model"]}', budget=budget)
    result = client.validate_api_key()
    assert calls == [("https://openrouter.ai/api/v1/key", "Bearer do-not-print-this-key")]
    assert result["valid"] is True
    assert result["limit_remaining"] == 12.5
    assert "do-not-print-this-key" not in json.dumps(result)


def test_omniroute_free_only_allows_task_profiles_but_blocks_paid_override(monkeypatch, tmp_path):
    db, project, budget = setup_budget(tmp_path)
    responses = [
        {"data": [{"id": "auto/fast", "object": "model"}, {"id": "auto/coding", "object": "model"}, {"id": "auto/smart", "object": "model"}]},
        {"id": "free-test", "model": "auto/smart", "choices": [{"message": {"content": "ok"}}],
         "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0}},
    ]
    calls = []
    def fake_urlopen(req, timeout=60):
        calls.append((req.full_url, req.method, req.data))
        return FakeResponse(responses.pop(0))
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = OpenRouterClient(enabled=True, api_key="omniroute-test-key", base_url="http://127.0.0.1:20128/v1",
                              routes_json='{"developer":["auto/coding"]}', budget=budget,
                              provider="omniroute", free_only=True)
    candidates = client.coding_model_candidates()
    assert [row["id"] for row in candidates] == ["auto/fast", "auto/coding", "auto/smart"]
    with pytest.raises(ModelRouterError, match="only auto/fast, auto/coding, and auto/smart"):
        client.complete(project_id=project, role="developer", system_prompt="system", user_prompt="task",
                        models_override=("paid/model",))
    reply = client.complete(project_id=project, role="developer", system_prompt="system", user_prompt="task",
                            models_override=("auto/smart",))
    assert reply.cost_usd == 0
    assert json.loads(calls[-1][2])["model"] == "auto/smart"
    assert budget.status().spent_usd == 0


def test_omniroute_free_mode_refuses_paid_charge(tmp_path, monkeypatch):
    db, project, budget = setup_budget(tmp_path)
    responses = [
        {"data": [{"id": "auto/coding"}]},
        {"id": "paid-result", "choices": [{"message": {"content": "unexpected"}}],
         "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.01}},
    ]
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=60: FakeResponse(responses.pop(0)))
    client = OpenRouterClient(enabled=True, api_key="omniroute-test-key", base_url="http://127.0.0.1:20128/v1",
                              routes_json='{"default":["auto/coding"]}', budget=budget,
                              provider="omniroute", free_only=True)
    with pytest.raises(ModelRouterError, match="positive usage charge"):
        client.complete(project_id=project, role="default", system_prompt="s", user_prompt="u")
    assert budget.status().spent_usd == pytest.approx(0.01)


def test_malformed_success_response_retains_reservation_instead_of_claiming_zero_cost(tmp_path, monkeypatch):
    db, project, budget = setup_budget(tmp_path)
    responses = [
        {"data": [{"id": "vendor/test-model", "name": "Test", "pricing": {"prompt": "0.000001", "completion": "0.000002"}}]},
        {"unexpected": "no choices and no usage"},
    ]
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=60: FakeResponse(responses.pop(0)))
    client = OpenRouterClient(enabled=True, api_key="unit-test-key", base_url="https://openrouter.ai/api/v1",
                              routes_json='{"default":["vendor/test-model"]}', budget=budget, max_output_tokens=200)
    with pytest.raises(ModelRouterError, match="reservation retained"):
        client.complete(project_id=project, role="default", system_prompt="s", user_prompt="u")
    with db.connect() as conn:
        row = conn.execute("SELECT status,reserved_usd FROM budget_reservations WHERE project_id=?", (project,)).fetchone()
        assert row["status"] == "unknown"
        assert row["reserved_usd"] > 0
        assert conn.execute("SELECT COUNT(*) FROM spend WHERE project_id=?", (project,)).fetchone()[0] == 0


def test_proxy_refuses_model_without_advertised_tool_support():
    from ai_dev_company.openrouter_proxy import OpenRouterTaskProxy
    proxy = OpenRouterTaskProxy(api_key="unit-test-key", model_id="vendor/chat-only",
                                base_url="https://openrouter.ai/api/v1", max_cost_usd=0.5)
    proxy._upstream = lambda method, path, data=None: (200, {}, json.dumps({"data": [
        {"id": "vendor/chat-only", "pricing": {"prompt": "0.000001", "completion": "0.000002"},
         "supported_parameters": ["temperature"]}
    ]}).encode())
    with pytest.raises(RuntimeError, match="does not advertise tool-calling support"):
        proxy._learn_price()


@pytest.mark.parametrize("failure", ["timeout", "http_503", "invalid_json"])
def test_uncertain_provider_failure_retains_reservation_and_does_not_fail_over(tmp_path, monkeypatch, failure):
    import io
    import urllib.error

    db, project, budget = setup_budget(tmp_path)
    catalog = {"data": [
        {"id": "vendor/first", "pricing": {"prompt": "0.000001", "completion": "0.000002"}},
        {"id": "vendor/fallback", "pricing": {"prompt": "0.000001", "completion": "0.000002"}},
    ]}
    calls = []
    def fake_urlopen(req, timeout=60):
        calls.append((req.full_url, req.method))
        if req.full_url.endswith("/models"):
            return FakeResponse(catalog)
        if failure == "timeout":
            raise urllib.error.URLError(TimeoutError("timeout"))
        if failure == "http_503":
            raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", {}, io.BytesIO(b'{"error":"busy"}'))
        return bad_json_marker
    bad_json_marker = None
    if failure == "invalid_json":
        class InvalidResponse(FakeResponse):
            def __init__(self, value):
                self.data = b"{not valid json"
        bad_json_marker = InvalidResponse(None)
    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    client = OpenRouterClient(enabled=True, api_key="unit-test-key", base_url="https://openrouter.ai/api/v1",
                              routes_json='{"default":["vendor/first","vendor/fallback"]}', budget=budget,
                              max_output_tokens=200)
    with pytest.raises(ModelRouterError, match="reservation retained|outcome is unknown"):
        client.complete(project_id=project, role="default", system_prompt="s", user_prompt="u")
    # One public catalog request plus only one provider call; no free backup retry after an uncertain outcome.
    assert len(calls) == 2
    with db.connect() as conn:
        row = conn.execute("SELECT status,reserved_usd FROM budget_reservations WHERE project_id=?", (project,)).fetchone()
        assert row["status"] == "unknown"
        assert row["reserved_usd"] > 0
```
