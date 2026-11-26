---
project: "ADC-current"
file: "tests/test_setup_proxy.py"
lang: "python"
size: 20234
lines: 357
mtime: "2026-10-29T21:46:44.562Z"
sha256: abda659d01602b42
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# tests/test_setup_proxy.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `tests/test_setup_proxy.py`

```python
import importlib.util
import json
import os
import subprocess
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_dev_company.cli import _eligible_coding_models, _write_env_settings
from ai_dev_company.openrouter_proxy import OpenRouterTaskProxy
from ai_dev_company.opencode import OpenCodeAdapter


def test_env_writer_preserves_existing_values_and_restricts_permissions(tmp_path):
    env = tmp_path / ".env"
    env.write_text("ADC_DAILY_BUDGET_USD=2\n# retain comment\nOPENROUTER_API_KEY=old\n", encoding="utf-8")
    _write_env_settings(env, {"OPENROUTER_API_KEY": "sk-or-new-secret", "ADC_MODEL_ROUTES_JSON": "'{\"ceo\":[\"vendor/model\"]}'"})
    text = env.read_text(encoding="utf-8")
    assert "ADC_DAILY_BUDGET_USD=2" in text
    assert "# retain comment" in text
    assert "OPENROUTER_API_KEY=sk-or-new-secret" in text
    assert "ADC_MODEL_ROUTES_JSON='{" in text
    assert env.stat().st_mode & 0o777 == 0o600


def test_opencode_docker_mode_requires_model_budget_and_key_before_run(tmp_path, monkeypatch):
    adapter = OpenCodeAdapter(True, mode="docker", image="not-needed", api_key="", default_model="")
    monkeypatch.setattr("ai_dev_company.opencode.shutil.which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr("ai_dev_company.opencode.os.geteuid", lambda: 1000)
    with pytest.raises(RuntimeError, match="API_KEY"):
        adapter._run_docker(tmp_path, "task", "openrouter/vendor/model", None, 0.50)


def test_task_proxy_keeps_real_key_upstream_and_rejects_unauthorized_or_other_model(monkeypatch):
    proxy = OpenRouterTaskProxy(api_key="real-secret-not-for-container", model_id="vendor/model",
                                base_url="https://openrouter.ai/api/v1", max_cost_usd=0.50)
    monkeypatch.setattr(proxy, "_learn_price", lambda: (setattr(proxy, "input_price", 0.000001), setattr(proxy, "output_price", 0.000002)))
    calls = []
    def fake_upstream(method, path, data=None):
        calls.append((method, path, data))
        if method == "POST":
            return 200, {"Content-Type": "application/json"}, json.dumps({
                "id": "resp", "choices": [{"message": {"content": "done"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.00002},
            }).encode()
        return 200, {"Content-Type": "application/json"}, b'{"data":[]}'
    monkeypatch.setattr(proxy, "_upstream", fake_upstream)
    with proxy:
        url = f"http://127.0.0.1:{proxy._server.server_address[1]}/api/v1/chat/completions"
        body = json.dumps({"model": "vendor/model", "messages": [{"role": "user", "content": "hello"}], "max_tokens": 100}).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as unauthorized:
            urllib.request.urlopen(req, timeout=3)
        assert unauthorized.value.code == 401
        req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json", "Authorization": "Bearer " + proxy.token})
        with urllib.request.urlopen(req, timeout=3) as response:
            payload = json.loads(response.read())
        assert payload["choices"][0]["message"]["content"] == "done"
        assert proxy.total_cost_usd == pytest.approx(0.00002)
        assert calls[0][0] == "POST"
        sent_body = json.loads(calls[0][2])
        assert sent_body["usage"] == {"include": True}
        # The proxy forwards the provider key only from its own host-side process; it isn't part of client body/env.
        assert "real-secret-not-for-container" not in calls[0][2].decode()


def test_task_proxy_rejects_unconfigured_model_before_upstream(monkeypatch):
    proxy = OpenRouterTaskProxy(api_key="secret", model_id="vendor/model", base_url="https://openrouter.ai/api/v1", max_cost_usd=0.5)
    monkeypatch.setattr(proxy, "_learn_price", lambda: (setattr(proxy, "input_price", 0.000001), setattr(proxy, "output_price", 0.000002)))
    calls = []
    monkeypatch.setattr(proxy, "_upstream", lambda *args, **kwargs: (calls.append(args) or (200, {"Content-Type":"application/json"}, b'{}')))
    with proxy:
        url = f"http://127.0.0.1:{proxy._server.server_address[1]}/api/v1/chat/completions"
        body = json.dumps({"model": "vendor/other", "messages": [{"role":"user", "content":"hi"}]}).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={"Authorization":"Bearer " + proxy.token, "Content-Type":"application/json"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req, timeout=3)
        assert exc.value.code == 403
    assert calls == []


def test_task_proxy_does_not_claim_provider_usage_when_no_model_request_occurred():
    proxy = OpenRouterTaskProxy(api_key="secret", model_id="vendor/model",
                                base_url="https://openrouter.ai/api/v1", max_cost_usd=0.5)
    assert proxy.request_count == 0
    assert proxy.cost_source == "no_provider_usage"


def test_omniroute_proxy_only_allows_subscription_alias_and_zero_cost(monkeypatch):
    proxy = OpenRouterTaskProxy(api_key="omni-key", model_id="auto/coding",
                                base_url="http://127.0.0.1:20128/v1", max_cost_usd=0.5,
                                provider="omniroute", free_only=True)
    calls = []
    def fake_upstream(method, path, data=None):
        calls.append((method, path, data))
        if method == "GET":
            return 200, {"Content-Type": "application/json"}, b'{"data":[{"id":"auto/coding"}]}'
        body = json.loads(data)
        assert body["model"] == "auto/coding"
        return 200, {"Content-Type": "application/json"}, json.dumps({
            "id": "omni-free", "choices": [{"message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0},
        }).encode()
    monkeypatch.setattr(proxy, "_upstream", fake_upstream)
    with proxy:
        url = f"http://127.0.0.1:{proxy._server.server_address[1]}/api/v1/chat/completions"
        body = json.dumps({"model": "auto/coding", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 100}).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Authorization": "Bearer " + proxy.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=3) as response:
            assert json.loads(response.read())["choices"][0]["message"]["content"] == "ok"
        assert proxy.total_cost_usd == 0
        assert proxy.cost_source == "provider_reported"
    with pytest.raises(RuntimeError, match="only auto/fast, auto/coding, and auto/smart"):
        OpenRouterTaskProxy(api_key="omni-key", model_id="provider/paid-model",
                            base_url="http://127.0.0.1:20128/v1", max_cost_usd=0.5,
                            provider="omniroute", free_only=True)._learn_price()


def test_task_proxy_works_over_unix_socket_for_networkless_executor(monkeypatch):
    proxy = OpenRouterTaskProxy(api_key="real-secret", model_id="vendor/model",
                                base_url="https://openrouter.ai/api/v1", max_cost_usd=0.5,
                                transport="unix", bridge_port=43127)
    monkeypatch.setattr(proxy, "_learn_price", lambda: (setattr(proxy, "input_price", 0.000001), setattr(proxy, "output_price", 0.000002)))
    def fake_upstream(method, path, data=None):
        if method == "POST":
            return 200, {"Content-Type": "application/json"}, json.dumps({
                "id": "unix-resp", "choices": [{"message": {"content": "unix bridge works"}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 6, "cost": 0.00003},
            }).encode()
        return 200, {"Content-Type": "application/json"}, b'{"data":[]}'
    monkeypatch.setattr(proxy, "_upstream", fake_upstream)
    bridge_spec = importlib.util.spec_from_file_location("adc_opencode_proxy_bridge", Path(__file__).resolve().parents[1] / "scripts/opencode_proxy_bridge.py")
    bridge_module = importlib.util.module_from_spec(bridge_spec)
    assert bridge_spec.loader is not None
    bridge_spec.loader.exec_module(bridge_module)
    with proxy:
        assert proxy.socket_path.exists()
        assert proxy.socket_dir.stat().st_mode & 0o777 == 0o700
        bridge = ThreadingHTTPServer(("127.0.0.1", 0), bridge_module.build_handler(str(proxy.socket_path)))
        thread = threading.Thread(target=bridge.serve_forever, daemon=True)
        thread.start()
        try:
            url = f"http://127.0.0.1:{bridge.server_address[1]}/api/v1/chat/completions"
            body = json.dumps({"model": "vendor/model", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 100}).encode()
            req = urllib.request.Request(url, data=body, method="POST", headers={
                "Authorization": "Bearer " + proxy.token, "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=3) as response:
                payload = json.loads(response.read())
            assert payload["choices"][0]["message"]["content"] == "unix bridge works"
            assert proxy.request_count == 1
            assert proxy.cost_source == "provider_reported"
        finally:
            bridge.shutdown()
            bridge.server_close()
            thread.join(timeout=2)
    assert proxy._socket_dir is None


def test_docker_executor_uses_network_none_and_never_passes_provider_key_to_container(tmp_path, monkeypatch):
    from ai_dev_company.opencode import OpenCodeAdapter

    workspace = tmp_path / "workspace" / "project"
    workspace.mkdir(parents=True)
    proxy_dir = tmp_path / "proxy"
    proxy_dir.mkdir()
    (proxy_dir / "proxy.sock").touch()
    class FakeProxy:
        def __init__(self, **kwargs):
            self.token = "temporary-task-token"
            self.total_cost_usd = 0.001
            self.usage_unknown = False
            self.request_count = 1
            self.cost_source = "provider_reported"
            self.socket_dir = proxy_dir
            self.container_base_url = "http://127.0.0.1:43127/api/v1"
        def __enter__(self): return self
        def __exit__(self, *args): return None
    monkeypatch.setattr("ai_dev_company.opencode.OpenRouterTaskProxy", FakeProxy)
    monkeypatch.setattr("ai_dev_company.opencode.shutil.which", lambda name: "/usr/bin/docker")
    monkeypatch.setattr("ai_dev_company.opencode.os.geteuid", lambda: 1000)
    monkeypatch.setattr("ai_dev_company.opencode.os.getuid", lambda: 1000)
    monkeypatch.setattr("ai_dev_company.opencode.os.getgid", lambda: 1000)
    calls = []
    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, "done", "")
    monkeypatch.setattr("ai_dev_company.opencode.subprocess.run", fake_run)
    adapter = OpenCodeAdapter(True, mode="docker", api_key="real-provider-key", default_model="openrouter/vendor/model")
    result = adapter._run_docker(workspace, "implement the task", "openrouter/vendor/model", "adc_build", 0.1)
    assert result.cost_usd == 0.001
    argv, kwargs = calls[0]
    assert argv[argv.index("--network") + 1] == "none"
    assert "--add-host" not in argv
    mount_idx = argv.index("--mount")
    assert "readonly" in argv[mount_idx + 1]
    assert "real-provider-key" not in repr(argv)
    assert "real-provider-key" not in kwargs["env"]["OPENCODE_CONFIG_CONTENT"]
    assert "temporary-task-token" in kwargs["env"]["OPENCODE_CONFIG_CONTENT"]


def test_setup_model_selector_excludes_chat_only_and_unpriced_models():
    values = [
        {"id": "vendor/with-tools", "prompt_price_per_token": "0.00001", "completion_price_per_token": "0.00002", "supports_tools": True},
        {"id": "vendor/chat-only", "prompt_price_per_token": "0.000001", "completion_price_per_token": "0.000002", "supports_tools": False},
        {"id": "vendor/unpriced", "prompt_price_per_token": None, "completion_price_per_token": None, "supports_tools": True},
    ]
    assert [row["id"] for row in _eligible_coding_models(values)] == ["vendor/with-tools"]


def test_task_proxy_reserves_estimated_budget_atomically_for_concurrent_requests(monkeypatch):
    from http.client import HTTPConnection
    from urllib.parse import urlsplit

    proxy = OpenRouterTaskProxy(api_key="secret", model_id="vendor/model",
                                base_url="https://openrouter.ai/api/v1", max_cost_usd=0.0003)
    proxy._learn_price = lambda: (setattr(proxy, "input_price", 0.000001), setattr(proxy, "output_price", 0.000001))
    upstream_entered = threading.Event()
    release_upstream = threading.Event()
    def fake_upstream(method, path, data=None):
        if method == "POST":
            upstream_entered.set()
            assert release_upstream.wait(timeout=3)
            return 200, {"Content-Type": "application/json"}, json.dumps({
                "id": "parallel", "choices": [{"message": {"content": "ok"}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "cost": 0.00002},
            }).encode()
        return 200, {"Content-Type": "application/json"}, b'{"data":[]}'
    monkeypatch.setattr(proxy, "_upstream", fake_upstream)

    first_result = {}
    def send_first():
        try:
            url = f"http://127.0.0.1:{proxy._server.server_address[1]}/api/v1/chat/completions"
        except AttributeError:
            # The proxy is started by the test thread before the request is spawned.
            url = first_result["url"]
        body = json.dumps({"model": "vendor/model", "messages": [{"role": "user", "content": "hello"}], "max_tokens": 100}).encode()
        req = urllib.request.Request(url, data=body, method="POST", headers={
            "Authorization": "Bearer " + proxy.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=4) as response:
                first_result["status"] = response.status
        except Exception as exc:
            first_result["error"] = exc

    with proxy:
        first_result["url"] = f"http://127.0.0.1:{proxy._server.server_address[1]}/api/v1/chat/completions"
        thread = threading.Thread(target=send_first, daemon=True)
        thread.start()
        assert upstream_entered.wait(timeout=2), "first request did not reach the provider stub"
        body = json.dumps({"model": "vendor/model", "messages": [{"role": "user", "content": "second"}], "max_tokens": 100}).encode()
        req = urllib.request.Request(first_result["url"], data=body, method="POST", headers={
            "Authorization": "Bearer " + proxy.token, "Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as blocked:
            urllib.request.urlopen(req, timeout=2)
        assert blocked.value.code == 402
        assert json.loads(blocked.value.read()) ["error"] == "task_budget_guard"
        release_upstream.set()
        thread.join(timeout=3)
        assert not thread.is_alive()
        assert "error" not in first_result
        assert proxy.request_count == 1
        assert proxy.total_cost_usd == pytest.approx(0.00002)
        assert proxy._reserved_estimate_usd == pytest.approx(0.0)


def test_host_mode_never_passes_real_openrouter_key_to_opencode_process(monkeypatch, tmp_path):
    workspace = tmp_path / "workspace" / "project"
    workspace.mkdir(parents=True)
    class FakeProxy:
        def __init__(self, **kwargs):
            assert kwargs["api_key"] == "real-provider-secret"
            assert kwargs["max_cost_usd"] == 0.2
            self.token = "task-scoped-token"
            self.container_base_url = "http://127.0.0.1:43331/api/v1"
            self.total_cost_usd = 0.012
            self.usage_unknown = False
            self.request_count = 2
            self.cost_source = "provider_reported"
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return None
    monkeypatch.setattr("ai_dev_company.opencode.OpenRouterTaskProxy", FakeProxy)
    monkeypatch.setattr("ai_dev_company.opencode.shutil.which", lambda name: "/usr/bin/opencode")
    monkeypatch.setattr("ai_dev_company.opencode.os.geteuid", lambda: 1000)
    calls = []
    def fake_run(argv, **kwargs):
        calls.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, "done", "")
    monkeypatch.setattr("ai_dev_company.opencode.subprocess.run", fake_run)
    adapter = OpenCodeAdapter(True, mode="host", command="opencode", api_key="real-provider-secret",
                              default_model="openrouter/vendor/model")
    result = adapter.run_task(workspace, tmp_path / "workspace", "Implement task", max_cost_usd=0.2)
    assert result.cost_usd == pytest.approx(0.012)
    argv, kwargs = calls[0]
    assert "real-provider-secret" not in repr(argv)
    assert "real-provider-secret" not in repr(kwargs["env"])
    assert "OPENROUTER_API_KEY" not in kwargs["env"]
    config = json.loads(kwargs["env"]["OPENCODE_CONFIG_CONTENT"])
    assert config["provider"]["openrouter"]["options"]["apiKey"] == "task-scoped-token"
    assert config["provider"]["openrouter"]["options"]["baseURL"] == "http://127.0.0.1:43331/api/v1"


def test_setup_does_not_save_key_if_authenticated_validation_fails(monkeypatch, tmp_path):
    from ai_dev_company.cli import _setup_command
    from ai_dev_company.config import Settings

    monkeypatch.chdir(tmp_path)
    settings = Settings(data_dir=tmp_path / "data", workspace_dir=tmp_path / "workspace")
    monkeypatch.setattr("ai_dev_company.cli.Settings.from_env", lambda: settings)
    monkeypatch.setattr("ai_dev_company.cli.getpass.getpass", lambda _: "bad-key-not-to-save")
    class FakeRouter:
        def validate_api_key(self):
            raise RuntimeError("OpenRouter returned HTTP 401 for /key")
        def available_models(self):
            raise AssertionError("model catalogue must not be used to validate a rejected API key")
    monkeypatch.setattr("ai_dev_company.cli._create_runtime", lambda *_: (None, None, None, FakeRouter(), None))
    result = _setup_command(SimpleNamespace(skip_build=True))
    assert result == 2
    env_file = tmp_path / ".env"
    assert not env_file.exists() or "bad-key-not-to-save" not in env_file.read_text(encoding="utf-8")


def test_task_proxy_retains_budget_and_blocks_more_calls_when_provider_usage_is_missing(monkeypatch):
    proxy = OpenRouterTaskProxy(api_key="secret", model_id="vendor/model",
                                base_url="https://openrouter.ai/api/v1", max_cost_usd=0.5)
    monkeypatch.setattr(proxy, "_learn_price", lambda: (setattr(proxy, "input_price", 0.000001), setattr(proxy, "output_price", 0.000002)))
    calls = []
    def fake_upstream(method, path, data=None):
        calls.append((method, path))
        if method == "POST":
            return 200, {"Content-Type": "application/json"}, b'{"choices":[{"message":{"content":"maybe billed"}}]}'
        return 200, {"Content-Type": "application/json"}, b'{"data":[]}'
    monkeypatch.setattr(proxy, "_upstream", fake_upstream)
    with proxy:
        url = f"http://127.0.0.1:{proxy._server.server_address[1]}/api/v1/chat/completions"
        def make_request():
            body = json.dumps({"model": "vendor/model", "messages": [{"role": "user", "content": "hello"}], "max_tokens": 100}).encode()
            return urllib.request.Request(url, data=body, method="POST", headers={
                "Authorization": "Bearer " + proxy.token, "Content-Type": "application/json"})
        with pytest.raises(urllib.error.HTTPError) as missing_usage:
            urllib.request.urlopen(make_request(), timeout=3)
        assert missing_usage.value.code == 502
        assert proxy.usage_unknown is True
        assert proxy._reserved_estimate_usd > 0
        with pytest.raises(urllib.error.HTTPError) as blocked:
            urllib.request.urlopen(make_request(), timeout=3)
        assert blocked.value.code == 402
    assert [method for method, _ in calls].count("POST") == 1
```
