"""Short-lived OpenRouter proxy for coding containers.

The real provider key stays in the orchestrator process. The sandbox receives only a
random task-scoped token for this proxy, which is stopped when the OpenCode run ends.
"""
from __future__ import annotations

import json
import math
import os
import secrets
import shutil
import socketserver
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .deepseek_direct import DEEPSEEK_MODEL_SPECS
from .omniroute_free import OMNIROUTE_FREE_MODEL_IDS


class ThreadingUnixHTTPServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True
    allow_reuse_address = True
    block_on_close = False


class ThreadingTCPHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    block_on_close = False


def _header(headers: dict[str, str], name: str, default: str = "") -> str:
    return next((str(value) for key, value in headers.items() if key.lower() == name.lower()), default)


class OpenRouterTaskProxy:
    def __init__(self, *, api_key: str, model_id: str, base_url: str,
                 max_cost_usd: float, timeout_seconds: int = 300,
                 transport: str = "tcp", bridge_port: int = 43127,
                 provider: str = "openrouter", free_only: bool = False):
        if not api_key.strip():
            raise ValueError("OpenRouter API key is required for task proxy")
        if not math.isfinite(float(max_cost_usd)) or max_cost_usd <= 0:
            raise ValueError("A finite positive task budget is required")
        self.api_key = api_key.strip()
        self.model_id = model_id.removeprefix("openrouter/")
        self.base_url = base_url.rstrip("/")
        self.provider = provider.strip().lower()
        self.free_only = bool(free_only)
        if self.provider not in {"openrouter", "omniroute", "deepseek"}:
            raise ValueError("Unsupported gateway provider")
        if self.provider == "omniroute" and not self.free_only:
            raise ValueError("OmniRoute task proxy requires free-only mode")
        self.max_cost_usd = float(max_cost_usd)
        self.timeout_seconds = max(10, int(timeout_seconds))
        self.transport = transport.strip().lower()
        if self.transport not in {"tcp", "unix"}:
            raise ValueError("proxy transport must be 'tcp' or 'unix'")
        self.bridge_port = int(bridge_port)
        if not 1 <= self.bridge_port <= 65535:
            raise ValueError("bridge_port must be a valid TCP port")
        self.token = secrets.token_urlsafe(32)
        self.input_price: float | None = None
        self.output_price: float | None = None
        self.total_cost_usd = 0.0
        self.request_count = 0
        self.all_costs_reported = True
        self.usage_unknown = False
        self._budget_lock = threading.Lock()
        # Includes in-flight estimates and estimates retained after uncertain provider outcomes.
        self._reserved_estimate_usd = 0.0
        self._server: ThreadingHTTPServer | ThreadingUnixHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._socket_dir: Path | None = None
        self._socket_path: Path | None = None

    def _upstream(self, method: str, path: str, data: bytes | None = None):
        parsed = urlsplit(path)
        if parsed.scheme or parsed.netloc or not path.startswith("/api/v1/"):
            raise ValueError("Unsupported upstream path")
        # OpenCode talks to an OpenRouter-shaped local endpoint. The actual gateway
        # base URL already includes its API prefix (OpenRouter /api/v1, OmniRoute /v1).
        upstream_path = path.removeprefix("/api/v1")
        request = urllib.request.Request(
            f"{self.base_url}{upstream_path}", data=data, method=method,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json",
                     "HTTP-Referer": "https://localhost/ai-dev-company", "X-Title": "AI Dev Company"},
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout_seconds) as response:
                payload = response.read(20 * 1024 * 1024)
                return response.status, dict(response.headers.items()), payload
        except urllib.error.HTTPError as exc:
            payload = exc.read(2 * 1024 * 1024)
            return exc.code, dict(exc.headers.items()) if exc.headers else {}, payload

    def _learn_price(self) -> None:
        if self.provider == "omniroute" and self.free_only:
            if self.model_id not in OMNIROUTE_FREE_MODEL_IDS:
                raise RuntimeError("Free-only OmniRoute mode allows only auto/fast, auto/coding, and auto/smart")
            status, _, raw = self._upstream("GET", "/api/v1/models")
            if status != 200:
                raise RuntimeError(f"OmniRoute model catalog request failed with HTTP {status}")
            try:
                rows = json.loads(raw.decode("utf-8")).get("data", [])
                available = any(isinstance(row, dict) and row.get("id") == self.model_id for row in rows)
            except (AttributeError, json.JSONDecodeError):
                available = False
            if not available:
                raise RuntimeError("OmniRoute does not expose the selected strict-free profile; refusing paid routes")
            self.input_price = self.output_price = 0.0
            return
        status, _, raw = self._upstream("GET", "/api/v1/models")
        if status != 200:
            raise RuntimeError(f"OpenRouter model catalog request failed with HTTP {status}")
        try:
            rows = json.loads(raw.decode("utf-8")).get("data", [])
            chosen = next((r for r in rows if isinstance(r, dict) and r.get("id") == self.model_id), None)
            if not chosen:
                raise RuntimeError("Configured OpenCode model is missing from the current OpenRouter catalog")
            if self.provider == "deepseek" and self.model_id in DEEPSEEK_MODEL_SPECS:
                spec = DEEPSEEK_MODEL_SPECS[self.model_id]
                price = chosen.get("pricing") if isinstance(chosen.get("pricing"), dict) else {}
                self.input_price = float(price.get("prompt", spec["prompt_price_per_token"]))
                self.output_price = float(price.get("completion", spec["completion_price_per_token"]))
            else:
                supported_parameters = chosen.get("supported_parameters") or []
                if not isinstance(supported_parameters, list) or "tools" not in {str(x).lower() for x in supported_parameters}:
                    raise RuntimeError("Configured OpenCode model does not advertise tool-calling support; choose a coding-compatible model")
                price = chosen.get("pricing", {})
                self.input_price = float(price["prompt"])
                self.output_price = float(price["completion"])
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            raise RuntimeError("Configured OpenCode model has no valid published input/output price") from None
        if (not math.isfinite(self.input_price) or not math.isfinite(self.output_price) or
                self.input_price < 0 or self.output_price < 0):
            raise RuntimeError("Configured OpenCode model has invalid published price")

    def start(self) -> "OpenRouterTaskProxy":
        self._learn_price()
        proxy = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = min(proxy.timeout_seconds, 10)

            def log_message(self, format, *args):  # never log credentials, prompts or payloads
                return

            def _drain_body(self) -> None:
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    return
                if 0 < size <= 65536:
                    try:
                        self.rfile.read(size)
                    except OSError:
                        pass

            def _reply(self, status: int, body: bytes, content_type: str = "application/json"):
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.close_connection = True
                self.end_headers()
                try:
                    self.wfile.write(body)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    pass

            def _authenticated(self) -> bool:
                return self.headers.get("Authorization", "") == "Bearer " + proxy.token

            def do_GET(self):
                if not self._authenticated():
                    self._reply(401, b'{"error":"unauthorized"}')
                    return
                if self.path != "/api/v1/models" and not (self.path.startswith("/api/v1/models/") and ".." not in self.path):
                    self._reply(404, b'{"error":"route_not_allowed"}')
                    return
                try:
                    status, headers, body = proxy._upstream("GET", self.path)
                    self._reply(status, body, _header(headers, "Content-Type", "application/json"))
                except Exception:
                    self._reply(502, b'{"error":"upstream_failed"}')

            def do_POST(self):
                if not self._authenticated():
                    self._drain_body()
                    self._reply(401, b'{"error":"unauthorized"}')
                    return
                if self.path != "/api/v1/chat/completions":
                    self._drain_body()
                    self._reply(404, b'{"error":"route_not_allowed"}')
                    return
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    self._reply(400, b'{"error":"invalid_content_length"}')
                    return
                if size < 1 or size > 8 * 1024 * 1024:
                    self._reply(413, b'{"error":"request_too_large"}')
                    return
                try:
                    body = json.loads(self.rfile.read(size).decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._reply(400, b'{"error":"invalid_json"}')
                    return
                if not isinstance(body, dict):
                    self._reply(400, b'{"error":"invalid_body"}')
                    return
                req_model = str(body.get("model", "")).removeprefix("openrouter/")
                if req_model != proxy.model_id:
                    self._reply(403, b'{"error":"model_not_allowed"}')
                    return
                if proxy.provider == "omniroute" and (not proxy.free_only or req_model not in OMNIROUTE_FREE_MODEL_IDS):
                    self._reply(403, b'{"error":"free_only_model_required"}')
                    return
                max_tokens = body.get("max_tokens", body.get("max_completion_tokens", 2048))
                try:
                    max_tokens = max(1, min(int(max_tokens), 8192))
                except (TypeError, ValueError):
                    self._reply(400, b'{"error":"invalid_max_tokens"}')
                    return
                # Conservative preflight: each UTF-8 byte is counted as an input token,
                # then 30% is added for request/provider overhead. This may over-reserve,
                # but avoids underestimating multilingual prompts.
                input_bytes = len(json.dumps(body.get("messages", []), ensure_ascii=False).encode("utf-8"))
                estimated_cost = (input_bytes * proxy.input_price + max_tokens * proxy.output_price) * 1.3
                if not math.isfinite(estimated_cost) or estimated_cost < 0:
                    self._reply(400, b'{"error":"invalid_cost_estimate"}')
                    return
                # ThreadingHTTPServer can accept concurrent OpenCode requests. Reserve before
                # forwarding so simultaneous requests cannot each spend the same remaining budget.
                guard_error = None
                with proxy._budget_lock:
                    if proxy.usage_unknown:
                        guard_error = (402, b'{"error":"usage_unknown_guard","message":"A previous provider request has unknown cost; task is stopped"}')
                    elif (proxy.total_cost_usd + proxy._reserved_estimate_usd + estimated_cost >
                          proxy.max_cost_usd + 1e-12):
                        guard_error = (402, b'{"error":"task_budget_guard","message":"Estimated request exceeds the remaining task budget"}')
                    else:
                        proxy._reserved_estimate_usd += estimated_cost
                if guard_error:
                    self._reply(*guard_error)
                    return
                if proxy.provider != "deepseek":
                    body["usage"] = {"include": True}
                upstream_path = "/api/v1/chat/completions"
                try:
                    status, headers, response_body = proxy._upstream("POST", upstream_path,
                                                                      json.dumps(body, ensure_ascii=False).encode("utf-8"))
                except Exception:
                    # Leave this estimate reserved: the upstream may have accepted the request
                    # before the connection failed. Block further calls for this task.
                    with proxy._budget_lock:
                        proxy.usage_unknown = True
                        proxy.all_costs_reported = False
                    self._reply(502, b'{"error":"upstream_failed"}')
                    return
                if status < 200 or status >= 300:
                    # Conservatively retain the estimate for any non-success response; we cannot
                    # prove the provider incurred zero billable usage.
                    with proxy._budget_lock:
                        proxy.usage_unknown = True
                        proxy.all_costs_reported = False
                    self._reply(status, response_body, _header(headers, "Content-Type", "application/json"))
                    return
                content_type = _header(headers, "Content-Type", "application/json")
                cost: float | None = None
                input_tokens = output_tokens = 0
                try:
                    if "text/event-stream" in content_type or body.get("stream"):
                        for line in response_body.decode("utf-8", errors="replace").splitlines():
                            if not line.startswith("data:"):
                                continue
                            chunk = line[5:].strip()
                            if not chunk or chunk == "[DONE]":
                                continue
                            try:
                                usage = json.loads(chunk).get("usage") or {}
                            except json.JSONDecodeError:
                                continue
                            if usage.get("cost") is not None:
                                cost = float(usage["cost"])
                            input_tokens = int(usage.get("prompt_tokens") or input_tokens)
                            output_tokens = int(usage.get("completion_tokens") or output_tokens)
                    else:
                        usage = json.loads(response_body.decode("utf-8")).get("usage") or {}
                        if usage.get("cost") is not None:
                            cost = float(usage["cost"])
                        input_tokens = int(usage.get("prompt_tokens") or 0)
                        output_tokens = int(usage.get("completion_tokens") or 0)
                except (ValueError, TypeError, json.JSONDecodeError):
                    cost = None
                if cost is None and (input_tokens or output_tokens):
                    cost = input_tokens * proxy.input_price + output_tokens * proxy.output_price
                    proxy.all_costs_reported = False
                if cost is None or not math.isfinite(float(cost)) or float(cost) < 0:
                    with proxy._budget_lock:
                        proxy.all_costs_reported = False
                        proxy.usage_unknown = True
                        # Keep the request's estimate reserved because actual usage is unknown.
                    self._reply(502, b'{"error":"provider_usage_missing","message":"Usage could not be verified; task stopped"}')
                    return
                if proxy.provider == "omniroute" and proxy.free_only and float(cost) > 1e-12:
                    with proxy._budget_lock:
                        proxy.all_costs_reported = False
                        proxy.usage_unknown = True
                        proxy.total_cost_usd += float(cost)
                        proxy.request_count += 1
                    self._reply(402, b'{"error":"paid_usage_detected","message":"Positive usage charge detected; task stopped"}')
                    return
                # Settle this request's estimate atomically against the verifiable charge.
                with proxy._budget_lock:
                    proxy._reserved_estimate_usd = max(0.0, proxy._reserved_estimate_usd - estimated_cost)
                    proxy.total_cost_usd += float(cost)
                    proxy.request_count += 1
                    budget_exceeded = (proxy.total_cost_usd + proxy._reserved_estimate_usd >
                                       proxy.max_cost_usd + 1e-9)
                # If provider-reported charge exceeds remaining budget, stop the coding run.
                if budget_exceeded:
                    self._reply(402, b'{"error":"task_budget_exceeded"}')
                    return
                self._reply(status, response_body, content_type)

            def do_PUT(self):
                self._reply(405, b'{"error":"method_not_allowed"}')

            def do_DELETE(self):
                self._reply(405, b'{"error":"method_not_allowed"}')

        if self.transport == "unix":
            self._socket_dir = Path(tempfile.mkdtemp(prefix="adc-task-proxy-"))
            os.chmod(self._socket_dir, 0o700)
            self._socket_path = self._socket_dir / "proxy.sock"
            self._server = ThreadingUnixHTTPServer(str(self._socket_path), Handler)
            os.chmod(self._socket_path, 0o600)
        else:
            self._server = ThreadingTCPHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        self._server.block_on_close = False
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            kwargs={"poll_interval": 0.05},
            name="adc-openrouter-task-proxy",
            daemon=True,
        )
        self._thread.start()
        return self

    @property
    def socket_dir(self) -> Path:
        if self.transport != "unix" or not self._socket_dir or not self._server:
            raise RuntimeError("A running Unix-socket proxy is required")
        return self._socket_dir

    @property
    def socket_path(self) -> Path:
        if self.transport != "unix" or not self._socket_path or not self._server:
            raise RuntimeError("A running Unix-socket proxy is required")
        return self._socket_path

    @property
    def container_base_url(self) -> str:
        if not self._server:
            raise RuntimeError("Proxy has not been started")
        if self.transport == "unix":
            return f"http://127.0.0.1:{self.bridge_port}/api/v1"
        return f"http://127.0.0.1:{self._server.server_address[1]}/api/v1"

    def close(self) -> None:
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread:
            self._thread.join(timeout=2)
            self._thread = None
        if self._socket_dir:
            shutil.rmtree(self._socket_dir, ignore_errors=True)
            self._socket_dir = None
            self._socket_path = None

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc, tb):
        self.close()

    @property
    def cost_source(self) -> str:
        if self.usage_unknown:
            return "usage_unknown_reservation_retained"
        if self.request_count == 0:
            return "no_provider_usage"
        return "provider_reported" if self.all_costs_reported else "estimated_from_provider_tokens"