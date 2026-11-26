---
project: "ADC-current"
file: "src/ai_dev_company/opencode.py"
lang: "python"
size: 12497
lines: 197
mtime: "2026-10-29T21:13:13.102Z"
sha256: 0bcdacab1b82bfc5
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# src/ai_dev_company/opencode.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `src/ai_dev_company/opencode.py`

```python
"""OpenCode adapter with a Docker-isolated execution mode and explicit host opt-in."""
from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from pathlib import Path

from .security import ensure_within_workspace, SecurityError
from .openrouter_proxy import OpenRouterTaskProxy


@dataclass(frozen=True)
class OpenCodeResult:
    returncode: int
    stdout: str
    stderr: str
    cost_usd: float | None = None
    cost_source: str = "operator_estimate_not_provider_reported"
    proxy_request_count: int = 0


class OpenCodeAdapter:
    def __init__(self, enabled: bool, command: str = "opencode", timeout_seconds: int = 900,
                 *, mode: str = "docker", image: str = "ai-dev-company-opencode:latest",
                 api_key: str = "", default_model: str = "",
                 openrouter_base_url: str = "https://openrouter.ai/api/v1", docker_command: str = "docker",
                 router_provider: str = "openrouter", free_only: bool = False):
        self.enabled = enabled
        self.command = command
        self.timeout_seconds = max(30, int(timeout_seconds))
        self.mode = mode.strip().lower()
        self.image = image
        self.api_key = api_key.strip()
        self.default_model = default_model.strip()
        self.openrouter_base_url = openrouter_base_url.rstrip("/")
        self.router_provider = router_provider.strip().lower()
        self.free_only = bool(free_only)
        self.docker_command = docker_command
        if self.mode not in {"docker", "host"}:
            raise ValueError("ADC_OPENCODE_MODE must be 'docker' or 'host'")

    def available(self) -> bool:
        if not self.enabled:
            return False
        if self.mode == "host":
            return shutil.which(self.command) is not None
        docker = shutil.which(self.docker_command)
        if docker is None:
            return False
        try:
            check = subprocess.run([docker, "image", "inspect", self.image], capture_output=True,
                                   text=True, timeout=8, check=False)
            return check.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def run_task(self, workspace: Path, workspace_root: Path, prompt: str,
                 model: str | None = None, agent: str | None = None,
                 max_cost_usd: float | None = None):
        if not self.enabled:
            raise SecurityError("OpenCode execution disabled; enable it after configuring the executor sandbox.")
        safe_workspace = ensure_within_workspace(workspace, workspace_root)
        selected_model = (model or self.default_model).strip() or None
        if self.mode == "docker":
            return self._run_docker(safe_workspace, prompt, selected_model, agent, max_cost_usd)
        return self._run_host(safe_workspace, workspace_root, prompt, selected_model, agent, max_cost_usd)

    def _run_host(self, workspace: Path, workspace_root: Path, prompt: str,
                  model: str | None, agent: str | None, max_cost_usd: float | None):
        """Unsafe host execution compatibility mode, still constrained by the task-scoped model proxy.

        The host-mode executor does not isolate filesystem/process privileges. It must not be used
        for untrusted code or on a sensitive workstation; the proxy at least keeps the provider key
        out of the OpenCode process and applies the same per-task model/spend restrictions.
        """
        if os.geteuid() == 0:
            raise SecurityError("Refusing host-mode OpenCode execution as root; use an unprivileged account and Docker mode.")
        executable = shutil.which(self.command)
        if executable is None:
            raise RuntimeError(f"OpenCode executable not found: {self.command}")
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured; refusing OpenCode execution without provider credentials")
        if not model or not model.startswith("openrouter/"):
            raise RuntimeError("Host OpenCode mode requires a model id in openrouter/<provider/model> format")
        if max_cost_usd is None or max_cost_usd <= 0:
            raise ValueError("Host OpenCode mode requires a positive per-task budget reservation")
        safe_workspace = ensure_within_workspace(workspace, workspace_root)
        model_id = model.removeprefix("openrouter/")
        proxy = OpenRouterTaskProxy(api_key=self.api_key, model_id=model_id,
                                    base_url=self.openrouter_base_url, max_cost_usd=max_cost_usd,
                                    timeout_seconds=min(self.timeout_seconds, 300), transport="tcp",
                                    provider=self.router_provider, free_only=self.free_only)
        with proxy:
            config_content = __import__("json").dumps({
                "provider": {"openrouter": {"options": {
                    "baseURL": proxy.container_base_url,
                    "apiKey": proxy.token,
                }}},
            }, separators=(",", ":"))
            argv = [executable, "run"]
            if model:
                argv.extend(["--model", model])
            if agent:
                argv.extend(["--agent", agent])
            argv.extend(["--dir", str(safe_workspace), prompt])
            allowed_env = {"PATH", "HOME", "USER", "LANG", "LC_ALL", "TERM", "TMPDIR",
                           "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME"}
            child_env = {k: v for k, v in os.environ.items() if k in allowed_env}
            child_env["OPENCODE_CONFIG_CONTENT"] = config_content
            try:
                completed = subprocess.run(argv, cwd=safe_workspace, env=child_env, capture_output=True, text=True,
                                           timeout=self.timeout_seconds, check=False, shell=False)
            except subprocess.TimeoutExpired:
                raise RuntimeError(f"OpenCode task timed out after {self.timeout_seconds} seconds; provider usage may be unknown") from None
            cost = None if proxy.usage_unknown or proxy.request_count == 0 else proxy.total_cost_usd
            return OpenCodeResult(completed.returncode, completed.stdout or "", completed.stderr or "",
                                  cost_usd=cost, cost_source=proxy.cost_source,
                                  proxy_request_count=proxy.request_count)

    def _run_docker(self, workspace: Path, prompt: str, model: str | None, agent: str | None,
                    max_cost_usd: float | None):
        docker = shutil.which(self.docker_command)
        if docker is None:
            raise RuntimeError("Docker CLI is not installed; install Docker Engine before running coding tasks")
        if not self.api_key:
            raise RuntimeError("OPENROUTER_API_KEY is not configured; refusing OpenCode execution without provider credentials")
        if os.geteuid() == 0:
            raise SecurityError("Refusing to run the orchestrator as root. Use a normal Linux user with Docker access.")
        if not model or not model.startswith("openrouter/"):
            raise RuntimeError("Docker OpenCode mode requires a model id in openrouter/<provider/model> format; run adc setup")
        if max_cost_usd is None or max_cost_usd <= 0:
            raise ValueError("Docker OpenCode mode requires a positive per-task budget reservation")
        docker = shutil.which(self.docker_command)
        task_container = "adc-opencode-" + uuid.uuid4().hex[:12]
        model_id = model.removeprefix("openrouter/")
        proxy = OpenRouterTaskProxy(api_key=self.api_key, model_id=model_id,
                                    base_url=self.openrouter_base_url, max_cost_usd=max_cost_usd,
                                    timeout_seconds=min(self.timeout_seconds, 300), transport="unix", bridge_port=43127,
                                    provider=self.router_provider, free_only=self.free_only)
        # The real provider key stays in this host process. OpenCode receives a temporary
        # token for one model and one task; the proxy shuts down after this run.
        with proxy:
            host_uid, host_gid = os.getuid(), os.getgid()
            config_content = __import__("json").dumps({
                "provider": {"openrouter": {"options": {
                    "baseURL": proxy.container_base_url,
                    "apiKey": proxy.token,
                }}},
                "agent": {
                    "adc_build": {"mode": "primary", "description": "Implement one approved task inside the isolated workspace",
                                  "permission": {"edit": "allow", "external_directory": "deny", "webfetch": "deny", "websearch": "deny", "task": "deny",
                                                 "bash": {"*": "allow", "git push*": "deny", "docker*": "deny", "sudo*": "deny", "su *": "deny", "rm -rf *": "deny"}}},
                    "adc_docs": {"mode": "primary", "description": "Write documentation/design files without shell access",
                                 "permission": {"edit": "allow", "bash": "deny", "external_directory": "deny", "webfetch": "deny", "websearch": "deny", "task": "deny"}},
                    "adc_qa": {"mode": "primary", "description": "Run checks in the workspace without modifying files",
                               "permission": {"edit": "deny", "external_directory": "deny", "webfetch": "deny", "websearch": "deny", "task": "deny",
                                              "bash": {"*": "allow", "git push*": "deny", "docker*": "deny", "sudo*": "deny", "su *": "deny", "rm -rf *": "deny"}}},
                    "adc_readonly": {"mode": "primary", "description": "Read-only planning and review",
                                     "permission": {"edit": "deny", "bash": "deny", "external_directory": "deny", "webfetch": "deny", "websearch": "deny", "task": "deny"}},
                },
            }, separators=(",", ":"))
            argv = [docker, "run", "--rm", "--init", "--name", task_container,
                    "--network", "none",
                    "--cpus", "2", "--memory", "4g", "--pids-limit", "256",
                    "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
                    "--tmpfs", "/tmp:rw,exec,nosuid,nodev,size=1g,mode=1777",
                    "--user", f"{host_uid}:{host_gid}",
                    "--env", "OPENCODE_CONFIG_CONTENT", "--env", "ADC_PROXY_SOCKET=/run/adc-proxy/proxy.sock",
                    "--env", "ADC_PROXY_PORT=43127", "--env", "HOME=/tmp",
                    "--env", "XDG_CONFIG_HOME=/tmp/config", "--env", "XDG_DATA_HOME=/tmp/data",
                    "--env", "XDG_CACHE_HOME=/tmp/cache", "--env", "NO_COLOR=1",
                    "--volume", f"{workspace}:/workspace:rw",
                    "--mount", f"type=bind,source={proxy.socket_dir},target=/run/adc-proxy,readonly",
                    "--workdir", "/workspace", self.image, "run"]
            if model:
                argv.extend(["--model", model])
            if agent:
                argv.extend(["--agent", agent])
            argv.extend(["--dir", "/workspace", prompt])
            child_env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                         "OPENCODE_CONFIG_CONTENT": config_content,
                         "ADC_PROXY_SOCKET": "/run/adc-proxy/proxy.sock", "ADC_PROXY_PORT": "43127"}
            try:
                completed = subprocess.run(argv, cwd=workspace, env=child_env, capture_output=True, text=True,
                                           timeout=self.timeout_seconds, check=False, shell=False)
            except subprocess.TimeoutExpired:
                # Best-effort cleanup if the Docker client times out while the container remains alive.
                subprocess.run([docker, "rm", "-f", task_container], capture_output=True, text=True, timeout=10, check=False)
                raise RuntimeError(f"OpenCode task timed out after {self.timeout_seconds} seconds; provider usage may be unknown") from None
            cost = None if proxy.usage_unknown or proxy.request_count == 0 else proxy.total_cost_usd
            return OpenCodeResult(completed.returncode, completed.stdout or "", completed.stderr or "",
                                  cost_usd=cost, cost_source=proxy.cost_source,
                                  proxy_request_count=proxy.request_count)
```
