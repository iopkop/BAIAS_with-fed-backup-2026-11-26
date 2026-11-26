import shutil
import subprocess
from pathlib import Path
from .security import ensure_within_workspace, SecurityError

class OpenCodeAdapter:
    def __init__(self, enabled: bool, command: str = "opencode", timeout_seconds: int = 900):
        self.enabled, self.command, self.timeout_seconds = enabled, command, timeout_seconds

    def available(self) -> bool:
        return self.enabled and shutil.which(self.command) is not None

    def run_task(self, workspace: Path, workspace_root: Path, prompt: str):
        if not self.enabled:
            raise SecurityError("OpenCode execution disabled; opt in explicitly.")
        if shutil.which(self.command) is None:
            raise RuntimeError(f"OpenCode executable not found: {self.command}")
        safe_workspace = ensure_within_workspace(workspace, workspace_root)
        return subprocess.run([self.command, "run", prompt], cwd=safe_workspace, capture_output=True,
                              text=True, timeout=self.timeout_seconds, check=False, shell=False)