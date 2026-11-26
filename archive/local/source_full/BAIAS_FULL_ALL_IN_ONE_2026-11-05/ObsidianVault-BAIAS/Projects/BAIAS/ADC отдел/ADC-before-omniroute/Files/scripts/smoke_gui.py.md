---
project: "ADC-before-omniroute"
file: "scripts/smoke_gui.py"
lang: "python"
size: 3409
lines: 84
mtime: "2026-10-26T16:50:44.000Z"
sha256: aec3863ada8de894
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# scripts/smoke_gui.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `scripts/smoke_gui.py`

```python
#!/usr/bin/env python3
"""Start the real ADC GUI locally and verify a few HTTP routes without external APIs."""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="adc-gui-smoke-") as data_dir:
        env = os.environ.copy()
        for key in list(env):
            if key.startswith("ADC_") or key == "OPENROUTER_API_KEY":
                env.pop(key, None)
        env["PYTHONPATH"] = str(root / "src")
        env["ADC_DATA_DIR"] = str(Path(data_dir) / "data")
        env["ADC_WORKSPACE_DIR"] = str(Path(data_dir) / "workspace")
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        proc = subprocess.Popen(
            [sys.executable, "-m", "ai_dev_company.cli", "gui", "--host", "127.0.0.1", "--port", str(port)],
            cwd=data_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        base = f"http://127.0.0.1:{port}"
        try:
            deadline = time.monotonic() + 15
            last_error = None
            while time.monotonic() < deadline:
                if proc.poll() is not None:
                    output = proc.stdout.read() if proc.stdout else ""
                    raise RuntimeError(f"GUI exited early ({proc.returncode}): {output[-1500:]}")
                try:
                    with urllib.request.urlopen(base + "/api/health", timeout=1) as response:
                        health = json.loads(response.read())
                    break
                except (OSError, urllib.error.URLError, TimeoutError) as exc:
                    last_error = exc
                    time.sleep(0.2)
            else:
                raise RuntimeError(f"GUI server did not start: {last_error}")

            with urllib.request.urlopen(base + "/", timeout=2) as response:
                home = response.read().decode("utf-8")
            with urllib.request.urlopen(base + "/static/app.js", timeout=2) as response:
                js = response.read().decode("utf-8")
            with urllib.request.urlopen(base + "/api/dashboard", timeout=2) as response:
                dashboard = json.loads(response.read())

            assert "AI Dev Company" in home
            assert "function loadDashboard" in js
            assert health["app"] == "ok"
            assert health["openrouter"] == "not_configured"
            assert health["opencode_available"] is False
            assert dashboard["projects"] == []
            assert dashboard["budget"] is not None
            print("PASS: live local GUI started and served /, /static/app.js, /api/health, /api/dashboard")
            print("PASS: unconfigured OpenRouter/OpenCode are reported truthfully; no external API was called")
            return 0
        finally:
            proc.terminate()
            try:
                proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate(timeout=5)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
```
