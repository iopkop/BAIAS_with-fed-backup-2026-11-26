"""Tests for direct DeepSeek API provider mode (ADC_ROUTER_PROVIDER=deepseek)."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path

import pytest

from ai_dev_company.budget import BudgetController
from ai_dev_company.config import Settings
from ai_dev_company.db import Database
from ai_dev_company.deepseek_direct import (
    DEEPSEEK_BASE_URL,
    DEEPSEEK_CEO_MODEL,
    DEEPSEEK_DEFAULT_MODEL,
    default_deepseek_routes_json,
)
from ai_dev_company.openrouter_proxy import OpenRouterTaskProxy, ThreadingTCPHTTPServer
from ai_dev_company.router import OpenRouterClient


class _MockDeepSeekServer:
    def __init__(self):
        self.last_post_body: dict | None = None
        parent = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format, *args):
                return

            def _send_json(self, code: int, data: dict):
                raw = json.dumps(data).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Connection", "close")
                self.close_connection = True
                self.end_headers()
                self.wfile.write(raw)
                self.wfile.flush()

            def do_GET(self):
                if self.headers.get("Authorization") != "Bearer sk-deepseek-test-123456":
                    self._send_json(401, {"error": {"message": "Invalid API key"}})
                    return
                if self.path == "/v1/models":
                    # Standard OpenAI-style response returned by api.deepseek.com/v1/models
                    # without OpenRouter's 'pricing' or 'supported_parameters' fields!
                    self._send_json(200, {
                        "object": "list",
                        "data": [
                            {"id": "deepseek-chat", "object": "model", "owned_by": "deepseek"},
                            {"id": "deepseek-reasoner", "object": "model", "owned_by": "deepseek"},
                        ],
                    })
                else:
                    self._send_json(404, {"error": "not_found"})

            def do_POST(self):
                size = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(size).decode("utf-8"))
                parent.last_post_body = body
                if "usage" in body:
                    # DeepSeek strict schema check: must not include OpenRouter's {"usage": {"include": true}}
                    self._send_json(400, {"error": {"message": "Unrecognized request argument: usage"}})
                    return
                self._send_json(200, {
                    "id": "chatcmpl-ds-001",
                    "object": "chat.completion",
                    "model": body.get("model", "deepseek-chat"),
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": "DeepSeek OK"}}],
                    "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
                })

        self.server = ThreadingTCPHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        self.thread.start()

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/v1"

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)


def test_deepseek_router_validates_models_and_completes_without_openrouter_fields(tmp_path: Path):
    mock_ds = _MockDeepSeekServer()
    try:
        db = Database(tmp_path / "adc.sqlite3")
        budget = BudgetController(db, 50.0, 70, 90, 5.0)
        client = OpenRouterClient(
            enabled=True,
            api_key="sk-deepseek-test-123456",
            base_url=mock_ds.base_url,
            routes_json=default_deepseek_routes_json(),
            budget=budget,
            provider="deepseek",
            free_only=False,
        )
        info = client.validate_api_key()
        assert info["valid"] is True
        assert info["label"] == "DeepSeek API key"

        models = client.available_models()
        by_id = {m["id"]: m for m in models}
        assert "deepseek-chat" in by_id
        assert "deepseek-reasoner" in by_id
        assert by_id["deepseek-chat"]["supports_tools"] is True
        assert float(by_id["deepseek-chat"]["prompt_price_per_token"]) > 0

        reply = client.complete(
            project_id=None,
            role="ceo",
            system_prompt="You are AI CEO.",
            user_prompt="Say OK.",
            max_tokens=128,
            purpose="deepseek unit test",
        )
        assert reply.text == "DeepSeek OK"
        assert reply.model == DEEPSEEK_CEO_MODEL
        assert reply.cost_usd > 0
        assert mock_ds.last_post_body is not None
        assert "usage" not in mock_ds.last_post_body
    finally:
        mock_ds.close()


def test_deepseek_task_proxy_learns_fallback_price_and_strips_usage_param():
    mock_ds = _MockDeepSeekServer()
    try:
        with OpenRouterTaskProxy(
            api_key="sk-deepseek-test-123456",
            model_id=DEEPSEEK_DEFAULT_MODEL,
            base_url=mock_ds.base_url,
            max_cost_usd=0.50,
            transport="tcp",
            provider="deepseek",
            free_only=False,
        ) as proxy:
            assert proxy.input_price is not None and proxy.input_price > 0
            assert proxy.output_price is not None and proxy.output_price > 0
    finally:
        mock_ds.close()


def test_settings_from_env_auto_configures_deepseek(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("ADC_ROUTER_PROVIDER", raising=False)
    monkeypatch.delenv("ADC_OPENROUTER_BASE_URL", raising=False)
    monkeypatch.delenv("ADC_MODEL_ROUTES_JSON", raising=False)
    monkeypatch.delenv("ADC_OPENCODE_MODEL", raising=False)
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-deepseek-auto-test-999999")

    s = Settings.from_env()
    assert s.router_provider == "deepseek"
    assert s.openrouter_api_key == "sk-deepseek-auto-test-999999"
    assert s.openrouter_base_url == DEEPSEEK_BASE_URL
    assert s.openrouter_enabled is True
    assert s.opencode_model == f"openrouter/{DEEPSEEK_DEFAULT_MODEL}"
    routes = json.loads(s.model_routes_json)
    assert routes["default"] == [DEEPSEEK_DEFAULT_MODEL]
    assert DEEPSEEK_CEO_MODEL in routes["ceo"]
