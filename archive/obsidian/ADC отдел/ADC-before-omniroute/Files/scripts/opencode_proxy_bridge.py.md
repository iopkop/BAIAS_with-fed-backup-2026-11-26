---
project: "ADC-before-omniroute"
file: "scripts/opencode_proxy_bridge.py"
lang: "python"
size: 4837
lines: 130
mtime: "2026-10-26T11:00:54.000Z"
sha256: ca000865c29212d5
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# scripts/opencode_proxy_bridge.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `scripts/opencode_proxy_bridge.py`

```python
#!/usr/bin/env python3
"""Localhost-to-Unix-socket HTTP bridge for an offline-network OpenCode task container.

The coding container gets only a task-scoped token, a mounted Unix socket, and loopback
HTTP. It has no Docker network and cannot use this bridge as an arbitrary URL proxy: the
host-side OpenRouterTaskProxy restricts paths, model IDs, token ceilings, and task spend.
"""
from __future__ import annotations

import http.client
import os
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MAX_BODY_BYTES = 8 * 1024 * 1024
MAX_RESPONSE_BYTES = 20 * 1024 * 1024


class UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, socket_path: str, timeout: float = 60):
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self.socket_path)
        self.sock = sock


def build_handler(socket_path: str):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            # Prompts, credentials and source fragments are deliberately not logged.
            return

        def _proxy(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self.send_error(400, "invalid content length")
                return
            if length < 0 or length > MAX_BODY_BYTES:
                self.send_error(413, "request too large")
                return
            body = self.rfile.read(length) if length else None
            forwarded = {}
            for name in ("Authorization", "Content-Type"):
                value = self.headers.get(name)
                if value:
                    forwarded[name] = value
            forwarded["Connection"] = "close"
            conn = UnixHTTPConnection(socket_path, timeout=300)
            try:
                conn.request(self.command, self.path, body=body, headers=forwarded)
                response = conn.getresponse()
                response_body = response.read(MAX_RESPONSE_BYTES + 1)
                if len(response_body) > MAX_RESPONSE_BYTES:
                    self.send_error(502, "upstream response too large")
                    return
                self.send_response(response.status)
                content_type = response.getheader("Content-Type", "application/json")
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(response_body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("Connection", "close")
                self.end_headers()
                try:
                    self.wfile.write(response_body)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            except (OSError, http.client.HTTPException, TimeoutError):
                try:
                    self.send_error(502, "task proxy unavailable")
                except (BrokenPipeError, ConnectionResetError):
                    pass
            finally:
                conn.close()
                self.close_connection = True

        def do_GET(self):
            self._proxy()

        def do_POST(self):
            self._proxy()

        def do_PUT(self):
            self.send_error(405, "method not allowed")

        def do_DELETE(self):
            self.send_error(405, "method not allowed")

    return Handler


def main() -> int:
    socket_path = os.environ.get("ADC_PROXY_SOCKET", "/run/adc-proxy/proxy.sock")
    try:
        port = int(os.environ.get("ADC_PROXY_PORT", "43127"))
    except ValueError:
        print("Invalid ADC_PROXY_PORT", file=sys.stderr)
        return 2
    if not os.path.exists(socket_path):
        print("Task-scoped LLM proxy socket is not mounted", file=sys.stderr)
        return 2
    server = ThreadingHTTPServer(("127.0.0.1", port), build_handler(socket_path))
    server.daemon_threads = True
    thread = threading.Thread(target=server.serve_forever, name="adc-opencode-local-llm-bridge", daemon=True)
    thread.start()
    try:
        # The image entrypoint is this bridge; remaining Docker CMD arguments go to OpenCode.
        result = subprocess.run(["opencode", *sys.argv[1:]], check=False, shell=False)
        return int(result.returncode)
    except FileNotFoundError:
        print("OpenCode executable is missing from executor image", file=sys.stderr)
        return 127
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


if __name__ == "__main__":
    raise SystemExit(main())
```
