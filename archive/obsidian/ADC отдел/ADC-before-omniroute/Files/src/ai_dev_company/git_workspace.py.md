---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/git_workspace.py"
lang: "python"
size: 8116
lines: 183
mtime: "2026-10-26T14:46:16.000Z"
sha256: 7318f4efd9700499
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/git_workspace.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/git_workspace.py`

```python
"""Local Git checkpoints for rollback and safe task handoff. No remotes or pushes are created."""
from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path


DEFAULT_GITIGNORE = """# Local credentials and machine state
.env
.env.*
!.env.example
*.pem
*.key
*.p12
*.pfx
credentials/
secrets/
.ssh/
input/
.adc-spec/
spec.extracted.md
.adc-data/
backups/
# Runtime/build artifacts
__pycache__/
*.py[cod]
.venv/
venv/
node_modules/
dist/
build/
coverage/
.pytest_cache/
.adc-worktrees/
"""


class GitWorkspaceError(RuntimeError):
    pass


def _run(workspace: Path, *args: str, timeout: int = 30) -> subprocess.CompletedProcess:
    git = shutil.which("git")
    if not git:
        raise GitWorkspaceError("Git is required for checkpointing; install git and rerun adc doctor")
    try:
        return subprocess.run([git, *args], cwd=workspace, capture_output=True, text=True,
                              timeout=timeout, check=False, shell=False)
    except subprocess.TimeoutExpired:
        raise GitWorkspaceError(f"git {' '.join(args[:2])} timed out") from None


def ensure_git_repository(workspace: Path) -> str | None:
    workspace = Path(workspace).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    if not (workspace / ".gitignore").exists():
        (workspace / ".gitignore").write_text(DEFAULT_GITIGNORE, encoding="utf-8")
    else:
        # Ensure common secret patterns are present without replacing the user's ignore rules.
        existing = (workspace / ".gitignore").read_text(encoding="utf-8", errors="replace")
        required = [".env", ".env.*", "!.env.example", "*.pem", "*.key", "secrets/", "input/", ".adc-worktrees/", "spec.extracted.md"]
        missing = [rule for rule in required if rule not in existing.splitlines()]
        if missing:
            with (workspace / ".gitignore").open("a", encoding="utf-8") as f:
                f.write("\n# AI Dev Company secret safeguards\n" + "\n".join(missing) + "\n")
    check = _run(workspace, "rev-parse", "--is-inside-work-tree")
    if check.returncode == 0 and check.stdout.strip() == "true":
        return _head(workspace)
    init = _run(workspace, "init", "--quiet")
    if init.returncode != 0:
        raise GitWorkspaceError("Could not initialize Git repository: " + (init.stderr or "unknown git error")[-500:])
    for key, value in (("user.name", "AI Dev Company"), ("user.email", "ai-dev-company@localhost"), ("commit.gpgsign", "false")):
        configured = _run(workspace, "config", "--local", key, value)
        if configured.returncode != 0:
            raise GitWorkspaceError("Could not configure local Git checkpoint identity")
    add = _run(workspace, "add", "-A")
    if add.returncode != 0:
        raise GitWorkspaceError("Could not stage initial project files: " + (add.stderr or "unknown")[-500:])
    staged = _run(workspace, "diff", "--cached", "--quiet")
    if staged.returncode != 0:
        commit = _run(workspace, "commit", "--quiet", "-m", "Initialize isolated AI development workspace")
        if commit.returncode != 0:
            raise GitWorkspaceError("Could not create initial checkpoint: " + (commit.stderr or "unknown")[-500:])
    return _head(workspace)


def _head(workspace: Path) -> str | None:
    result = _run(workspace, "rev-parse", "HEAD")
    return result.stdout.strip() if result.returncode == 0 else None


def create_task_worktree(workspace: Path, task_id: str) -> Path:
    """Create an isolated detached worktree from HEAD for one parallel coding task."""
    workspace = Path(workspace).resolve()
    ensure_git_repository(workspace)
    status = _run(workspace, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0 or status.stdout.strip():
        raise GitWorkspaceError("Parallel execution requires a clean main workspace; commit or inspect pending changes first")
    safe_id = re.sub(r"[^a-zA-Z0-9_-]+", "-", str(task_id)).strip("-")[:64]
    if not safe_id:
        raise GitWorkspaceError("Invalid task identifier for isolated worktree")
    base = workspace / ".adc-worktrees"
    base.mkdir(parents=True, exist_ok=True)
    worktree = (base / safe_id).resolve()
    if base.resolve() not in worktree.parents:
        raise GitWorkspaceError("Worktree path escapes its dedicated directory")
    if worktree.exists():
        raise GitWorkspaceError(f"Task worktree already exists: {worktree}")
    result = _run(workspace, "worktree", "add", "--detach", "--quiet", str(worktree), "HEAD", timeout=60)
    if result.returncode != 0:
        raise GitWorkspaceError("Could not create isolated task worktree: " + (result.stderr or "unknown Git error")[-500:])
    return worktree


def merge_task_commit(workspace: Path, commit_hash: str) -> str:
    """Merge a completed worktree commit; abort and raise on conflict, never auto-resolve."""
    workspace = Path(workspace).resolve()
    if not re.fullmatch(r"[0-9a-fA-F]{7,40}", str(commit_hash)):
        raise GitWorkspaceError("Invalid task checkpoint identifier")
    result = _run(workspace, "merge", "--no-edit", commit_hash, timeout=120)
    if result.returncode != 0:
        _run(workspace, "merge", "--abort", timeout=30)
        raise GitWorkspaceError("Parallel task merge conflict; automatic conflict resolution is disabled: " +
                                (result.stderr or result.stdout or "unknown merge error")[-1000:])
    head = _head(workspace)
    if not head:
        raise GitWorkspaceError("Could not determine HEAD after task merge")
    return head


def remove_task_worktree(workspace: Path, worktree: Path) -> None:
    workspace = Path(workspace).resolve()
    worktree = Path(worktree).resolve()
    base = (workspace / ".adc-worktrees").resolve()
    if base not in worktree.parents:
        raise GitWorkspaceError("Refusing to remove a worktree outside .adc-worktrees")
    result = _run(workspace, "worktree", "remove", "--force", str(worktree), timeout=60)
    if result.returncode != 0:
        raise GitWorkspaceError("Could not remove task worktree: " + (result.stderr or "unknown Git error")[-500:])
    try:
        base.rmdir()
    except OSError:
        pass


def commit_workspace_changes(workspace: Path, task_id: str, title: str) -> str | None:
    workspace = Path(workspace).resolve()
    ensure_git_repository(workspace)
    status = _run(workspace, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0:
        raise GitWorkspaceError("Could not inspect workspace changes")
    if not status.stdout.strip():
        return None
    add = _run(workspace, "add", "-A")
    if add.returncode != 0:
        raise GitWorkspaceError("Could not stage task changes: " + (add.stderr or "unknown")[-500:])
    staged = _run(workspace, "diff", "--cached", "--quiet")
    if staged.returncode == 0:
        return None
    safe_title = " ".join(str(title).split())[:100]
    commit = _run(workspace, "commit", "--quiet", "-m", f"AI task {task_id}: {safe_title}")
    if commit.returncode != 0:
        raise GitWorkspaceError("Task changes could not be checkpointed: " + (commit.stderr or "unknown")[-500:])
    return _head(workspace)


def require_clean_workspace(workspace: Path) -> None:
    """Prevent the coding agent from accidentally committing operator-owned changes."""
    workspace = Path(workspace).resolve()
    if not (workspace / ".git").exists() and not (workspace / ".git").is_file():
        raise GitWorkspaceError("Project workspace is not a Git checkout; initialize it before executing tasks")
    status = _run(workspace, "status", "--porcelain", "--untracked-files=all")
    if status.returncode != 0:
        raise GitWorkspaceError("Could not inspect the Git workspace before task execution")
    if status.stdout.strip():
        preview = "\n".join(status.stdout.strip().splitlines()[:12])
        raise GitWorkspaceError(
            "Workspace contains uncommitted changes. ADC will not run a task that could commit operator-owned files. "
            "Review/commit or move those changes first. Git status:\n" + preview
        )
```
