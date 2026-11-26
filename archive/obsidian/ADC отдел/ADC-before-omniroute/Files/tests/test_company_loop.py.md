---
project: "ADC-before-omniroute"
file: "tests/test_company_loop.py"
lang: "python"
size: 11839
lines: 214
mtime: "2026-10-29T20:54:24.000Z"
sha256: 280fff1eaa6985d0
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_company_loop.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_company_loop.py`

```python
"""Offline integration test for CEO planning -> approvals/dependencies -> coding runner -> Git checkpoint."""
from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace
from pathlib import Path

from ai_dev_company.ai_planner import AICEOPlanner
from ai_dev_company.budget import BudgetController
from ai_dev_company.db import Database
from ai_dev_company.orchestrator import TaskOrchestrator
from ai_dev_company.service import CompanyService


PLAN = {
    "summary": "Build a minimal application in three verifiable stages.",
    "tasks": [
        {"title": "Analyze specification", "description": "Document requirements and acceptance criteria.",
         "role": "project_analyst", "risk": "low", "depends_on": [],
         "acceptance_criteria": ["Requirements are recorded"], "model_id": "vendor/cheap-tools",
         "model_reason": "Bounded analysis can use the economical model."},
        {"title": "Implement core", "description": "Implement the main requested behavior.",
         "role": "developer", "risk": "low", "depends_on": [0],
         "acceptance_criteria": ["Core source file exists"], "model_id": "vendor/cheap-tools",
         "model_reason": "The implementation is small and tool-compatible."},
        {"title": "Test and hand off", "description": "Run checks and document the outcome.",
         "role": "qa", "risk": "low", "depends_on": [1],
         "acceptance_criteria": ["Checks are documented"], "model_id": "vendor/cheap-tools",
         "model_reason": "The verification scope is limited."},
    ],
}


class FakeRouter:
    max_output_tokens = 3000

    def coding_model_candidates(self):
        return [{"id": "vendor/cheap-tools", "name": "Cheap tools", "input_per_million": 0.2,
                 "output_per_million": 0.4, "context_length": 8192}]

    def complete(self, **kwargs):
        return SimpleNamespace(text=json.dumps(PLAN), model="fake/offline-model", cost_usd=0.001)


class FakeOpenCode:
    def __init__(self):
        self.calls = []

    def available(self):
        return True

    def run_task(self, workspace, workspace_root, prompt, model=None, agent=None, max_cost_usd=None):
        assert workspace_root in workspace.parents
        assert max_cost_usd and max_cost_usd > 0
        assert "Do not access production systems" in prompt
        self.calls.append({"agent": agent, "prompt": prompt})
        marker = workspace / "smoke-output.txt"
        marker.write_text(marker.read_text(encoding="utf-8") + f"task-{len(self.calls)}\n" if marker.exists() else f"task-{len(self.calls)}\n", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="fake executor completed", stderr="", cost_usd=0.001,
                               cost_source="provider_reported", proxy_request_count=1)


def test_company_loop_from_spec_to_sequential_checkpointed_tasks(tmp_path):
    spec = tmp_path / "requirements.md"
    spec.write_text("Build a small local demo app. Include tests and setup notes.", encoding="utf-8")
    db = Database(tmp_path / "data" / "adc.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project_id = service.init_project("company-loop-smoke", spec)

    ai_plan = AICEOPlanner(FakeRouter(), max_tasks=6).plan(
        project_id=project_id, project_name="company-loop-smoke", spec_text=spec.read_text(encoding="utf-8"))
    created = service.create_plan_from_ai(project_id, ai_plan)
    assert len(created) == 3
    assert created[1]["depends_on"] == [created[0]["id"]]
    assert created[2]["depends_on"] == [created[1]["id"]]

    budget = BudgetController(db, budget_usd=100, warn_percent=70, pause_percent=90, daily_budget_usd=100)
    executor = FakeOpenCode()
    settings = SimpleNamespace(max_parallel_agents=2, opencode_reserve_usd=0.1)
    orchestrator = TaskOrchestrator(db, workspace_root, settings, budget, executor, model_client=FakeRouter())
    results = orchestrator.run_ready(project_id, reserve_usd=0.1, max_tasks=5)
    assert [row["status"] for row in results] == ["completed"] * 3
    assert len(executor.calls) == 3
    assert (workspace_root / project_id / "smoke-output.txt").read_text(encoding="utf-8").splitlines() == ["task-1", "task-2", "task-3"]

    with db.connect() as conn:
        states = conn.execute("SELECT status,plan_source FROM tasks WHERE project_id=? ORDER BY created_at,id", (project_id,)).fetchall()
        commits = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=workspace_root / project_id,
                                 capture_output=True, text=True, check=True)
        spent = conn.execute("SELECT COUNT(*) FROM spend WHERE project_id=?", (project_id,)).fetchone()[0]
    assert all(row["status"] == "completed" and row["plan_source"] == "ai_ceo" for row in states)
    assert int(commits.stdout.strip()) == 4  # initial checkpoint + one checkpoint per executed task
    assert spent == 3


def test_company_loop_from_plain_language_brief_to_generated_spec_and_checkpoints(tmp_path):
    from ai_dev_company.cli import _generate_spec_for_existing_project, _plan_ai_for_existing_project

    generated_spec = ("# Technical specification\n\n## Scope\n\nA local notes API.\n\n"
                      "## Functional requirements\n\n" + (
                          "The local application stores notes using a SQLite database and exposes a JSON API. " * 5) +
                      "\n\n## Acceptance criteria and tests\n\nExpected behavior must be covered by tests.\n")

    class BriefThenPlanRouter:
        max_output_tokens = 3000
        def coding_model_candidates(self):
            return [{"id": "vendor/cheap-tools", "name": "Cheap tools", "input_per_million": 0.2,
                     "output_per_million": 0.4, "context_length": 8192}]
        def __init__(self):
            self.calls = []
        def complete(self, **kwargs):
            self.calls.append(kwargs)
            if "draft technical specification" in kwargs.get("purpose", ""):
                return SimpleNamespace(text=generated_spec, model="fake/spec-model", cost_usd=0.001)
            return SimpleNamespace(text=json.dumps(PLAN), model="fake/plan-model", cost_usd=0.001)

    db = Database(tmp_path / "data" / "adc.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project_id = service.init_project("brief-company-loop")
    project_workspace = workspace_root / project_id
    brief_path = project_workspace / "input" / "brief.md"
    brief_path.parent.mkdir(parents=True, exist_ok=True)
    brief_path.write_text("Make a small local notes API with SQLite, tests, and startup instructions.", encoding="utf-8")
    with db.connect() as conn:
        conn.execute("UPDATE projects SET spec_path=? WHERE id=?", (str(brief_path), project_id))

    fake_router = BriefThenPlanRouter()
    spec_result = _generate_spec_for_existing_project(project_id, db, service, fake_router)
    assert Path(spec_result["spec_path"]).is_file()
    assert Path(spec_result["spec_path"]).read_text(encoding="utf-8").startswith("# Technical specification")
    plan_result = _plan_ai_for_existing_project(project_id, 6, db, service, fake_router)
    assert len(plan_result["tasks"]) == 3
    assert len(fake_router.calls) == 2

    budget = BudgetController(db, budget_usd=100, warn_percent=70, pause_percent=90, daily_budget_usd=100)
    executor = FakeOpenCode()
    orchestrator = TaskOrchestrator(db, workspace_root,
                                    SimpleNamespace(max_parallel_agents=2, opencode_reserve_usd=0.1),
                                    budget, executor, model_client=fake_router)
    results = orchestrator.run_ready(project_id, reserve_usd=0.1, max_tasks=5)
    assert [row["status"] for row in results] == ["completed"] * 3
    assert all(spec_result["spec_path"] in item["prompt"] for item in executor.calls)
    assert (project_workspace / "smoke-output.txt").is_file()
    with db.connect() as conn:
        task_states = conn.execute("SELECT status FROM tasks WHERE project_id=?", (project_id,)).fetchall()
        events = {row["event_type"] for row in conn.execute("SELECT event_type FROM events WHERE project_id=?", (project_id,))}
    assert all(row["status"] == "completed" for row in task_states)
    assert "ai_ceo_specification_generated" in events
    assert "ai_ceo_plan_created" in events


class ParallelFakeOpenCode:
    def __init__(self, project_workspace):
        import threading
        self.project_workspace = project_workspace
        self.counter = 0
        self.lock = threading.Lock()
        self.barrier = threading.Barrier(2)
        self.first_wave_names = []

    def available(self):
        return True

    def run_task(self, workspace, workspace_root, prompt, model=None, agent=None, max_cost_usd=None):
        import re
        title = prompt.split("Task: ", 1)[1].splitlines()[0]
        with self.lock:
            self.counter += 1
            number = self.counter
        # Force the first two independent tasks to overlap; a sequential runner would time out.
        if number <= 2:
            self.barrier.wait(timeout=3)
        if title == "Test integration wave":
            assert (workspace / "parallel-analyze-specification.txt").is_file()
            assert (workspace / "parallel-implement-core.txt").is_file()
        safe = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        (workspace / f"parallel-{safe}.txt").write_text(f"complete: {title}\n", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="parallel fake completed", stderr="", cost_usd=0.001,
                               cost_source="provider_reported", proxy_request_count=1)


def test_parallel_coding_uses_isolated_worktrees_merges_and_respects_dependencies(tmp_path):
    spec = tmp_path / "requirements.md"
    spec.write_text("Build a demo with tests", encoding="utf-8")
    db = Database(tmp_path / "data" / "adc.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project_id = service.init_project("parallel-smoke", spec)
    tasks = (
        __import__("ai_dev_company.planner", fromlist=["PlannedTask"]).PlannedTask(
            "Analyze specification", "Analyze requirements.", "project_analyst", "low", (), ("Requirements listed",)),
        __import__("ai_dev_company.planner", fromlist=["PlannedTask"]).PlannedTask(
            "Implement core", "Implement isolated core module.", "developer", "low", (), ("Core module exists",)),
        __import__("ai_dev_company.planner", fromlist=["PlannedTask"]).PlannedTask(
            "Test integration wave", "Test outputs from previous tasks.", "qa", "low", (0, 1), ("Both prior outputs are present",)),
    )
    plan = SimpleNamespace(summary="Parallel plan", tasks=tasks, model="fake/offline-model", cost_usd=0.001)
    created = service.create_plan_from_ai(project_id, plan)
    budget = BudgetController(db, 100, 70, 90, 100)
    executor = ParallelFakeOpenCode(workspace_root / project_id)
    orchestrator = TaskOrchestrator(db, workspace_root, SimpleNamespace(max_parallel_agents=2, opencode_reserve_usd=0.1), budget, executor)
    results = orchestrator.run_parallel_ready(project_id, reserve_usd=0.1, max_tasks=3, max_workers=2)
    assert len(results) == 3
    assert all(row["status"] == "completed" for row in results)
    assert all((workspace_root / project_id / f"parallel-{name}.txt").is_file() for name in (
        "analyze-specification", "implement-core", "test-integration-wave"))
    assert not (workspace_root / project_id / ".adc-worktrees").exists()
    with db.connect() as conn:
        states = conn.execute("SELECT status FROM tasks WHERE project_id=?", (project_id,)).fetchall()
    assert all(row["status"] == "completed" for row in states)
```
