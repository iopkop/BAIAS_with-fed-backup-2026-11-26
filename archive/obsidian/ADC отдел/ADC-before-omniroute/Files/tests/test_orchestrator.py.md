---
project: "ADC-before-omniroute"
file: "tests/test_orchestrator.py"
lang: "python"
size: 13690
lines: 279
mtime: "2026-10-29T20:57:17.000Z"
sha256: ebde795652aceb69
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_orchestrator.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_orchestrator.py`

```python
from types import SimpleNamespace
import subprocess

import pytest

from ai_dev_company.approvals import decide_approval
from ai_dev_company.budget import BudgetController
from ai_dev_company.db import Database
from ai_dev_company.orchestrator import ApprovalRequired, TaskOrchestrator
from ai_dev_company.service import CompanyService


class FakeOpenCode:
    def __init__(self):
        self.called = False
        self.last_model = None
        self.last_model = None

    def available(self):
        return True

    def run_task(self, workspace, workspace_root, prompt, model=None, agent=None, max_cost_usd=None):
        self.called = True
        self.last_model = model
        self.last_model = model
        assert workspace_root in workspace.parents
        assert "Do not access production systems" in prompt
        return subprocess.CompletedProcess(["fake-opencode"], 0, "done", "")


def test_medium_risk_task_requires_task_specific_approval_before_execution(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project = service.init_project("orchestrator-test", None)
    tasks = service.create_plan(project)
    task = next(task for task in tasks if task["risk"] == "medium")
    budget = BudgetController(db, 10, 70, 90, 5)
    opencode = FakeOpenCode()
    settings = SimpleNamespace(max_parallel_agents=2)
    orchestrator = TaskOrchestrator(db, workspace_root, settings, budget, opencode)

    with pytest.raises(ApprovalRequired, match="task-specific approval"):
        orchestrator.run_task(project, task["id"], reserve_usd=0.25)
    assert not opencode.called
    with db.connect() as conn:
        row = conn.execute("SELECT status FROM tasks WHERE id=?", (task["id"],)).fetchone()
        assert row["status"] == "planned"
        assert conn.execute("SELECT COUNT(*) FROM budget_reservations").fetchone()[0] == 0

    with db.connect() as conn:
        approval = conn.execute("SELECT id FROM approvals WHERE project_id=? AND task_id=? AND status='pending' LIMIT 1",
                                (project, task["id"])).fetchone()
    assert approval is not None
    decide_approval(db, project, approval["id"], True, "human-reviewer")
    result = orchestrator.run_task(project, task["id"], reserve_usd=0.25)
    assert result["status"] == "completed"
    assert opencode.called
    with db.connect() as conn:
        assert conn.execute("SELECT status FROM tasks WHERE id=?", (task["id"],)).fetchone()[0] == "completed"
        spend = conn.execute("SELECT amount_usd,purpose FROM spend WHERE project_id=?", (project,)).fetchone()
        assert spend["amount_usd"] == pytest.approx(0.25)
        assert "operator_estimate_not_provider_reported" in spend["purpose"]

    with pytest.raises(ValueError, match="already completed"):
        orchestrator.run_task(project, task["id"], reserve_usd=0.25)


def test_task_without_provider_usage_releases_estimate_instead_of_recording_fake_spend(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project = service.init_project("no-provider-usage", None)
    task = service.create_plan(project)[0]
    budget = BudgetController(db, 10, 70, 90, 5)
    class NoUsageExecutor(FakeOpenCode):
        def run_task(self, workspace, workspace_root, prompt, model=None, agent=None, max_cost_usd=None):
            self.called = True
            return SimpleNamespace(returncode=0, stdout="done", stderr="", cost_usd=None,
                                   cost_source="no_provider_usage", proxy_request_count=0)
    executor = NoUsageExecutor()
    orchestrator = TaskOrchestrator(db, workspace_root, SimpleNamespace(max_parallel_agents=2), budget, executor)
    result = orchestrator.run_task(project, task["id"], reserve_usd=0.25)
    assert result["status"] == "completed"
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM spend WHERE project_id=?", (project,)).fetchone()[0] == 0
        reservation = conn.execute("SELECT status FROM budget_reservations WHERE project_id=?", (project,)).fetchone()
    assert reservation["status"] == "failed"
    assert budget.status().reserved_usd == 0


def test_task_uses_ceo_assigned_model_and_keeps_reason(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project = service.init_project("task-model-choice")
    task = service.create_plan(project)[0]
    with db.connect() as conn:
        conn.execute("UPDATE tasks SET model_id=?,model_reason=? WHERE id=?",
                     ("vendor/selected", "Small bounded change", task["id"]))
    executor = FakeOpenCode()
    budget = BudgetController(db, 10, 70, 90, 5)
    orchestrator = TaskOrchestrator(db, workspace_root, SimpleNamespace(max_parallel_agents=1), budget, executor)
    result = orchestrator.run_task(project, task["id"], reserve_usd=0.25)
    assert executor.last_model == "openrouter/vendor/selected"
    assert result["model_id"] == "openrouter/vendor/selected"
    assert result["model_reason"] == "Small bounded change"


def test_successful_task_gets_independent_post_run_review_with_separate_budget_cap(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project = service.init_project("independent-review")
    task = service.create_plan(project)[0]

    class WritingExecutor(FakeOpenCode):
        def run_task(self, workspace, workspace_root, prompt, model=None, agent=None, max_cost_usd=None):
            self.called = True
            self.last_model = model
            (workspace / "reviewed.txt").write_text("implemented\n", encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="done", stderr="", cost_usd=0.01,
                                   cost_source="provider_reported", proxy_request_count=1)

    class Reviewer:
        def __init__(self):
            self.calls = []

        def routes_for(self, role):
            assert role == "reviewer"
            return ("vendor/reviewer", "vendor/coder")

        def complete(self, **kwargs):
            self.calls.append(kwargs)
            return SimpleNamespace(text="PASS — критерии проверены.", model="vendor/reviewer",
                                   input_tokens=100, output_tokens=20, cost_usd=0.002)

    reviewer = Reviewer()
    executor = WritingExecutor()
    budget = BudgetController(db, 10, 70, 90, 5)
    orchestrator = TaskOrchestrator(db, workspace_root,
                                    SimpleNamespace(max_parallel_agents=1, opencode_model="openrouter/vendor/coder"),
                                    budget, executor, reviewer)
    result = orchestrator.run_task(project, task["id"], reserve_usd=0.25)
    assert result["review"]["status"] == "completed"
    assert result["review"]["model_id"] == "vendor/reviewer"
    assert reviewer.calls[0]["models_override"] == ("vendor/reviewer",)
    assert reviewer.calls[0]["max_cost_usd"] == pytest.approx(0.025)
    with db.connect() as conn:
        row = conn.execute("SELECT role,status,model,review_text FROM agent_runs WHERE task_id=? AND role='reviewer'", (task["id"],)).fetchone()
    assert tuple(row) == ("reviewer", "completed", "vendor/reviewer", "PASS — критерии проверены.")


def test_run_ready_retries_nonzero_executor_exit_with_bounded_feedback(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project = service.init_project("bounded-retry", None)
    task = service.create_plan(project)[0]

    class RetryExecutor(FakeOpenCode):
        def __init__(self):
            super().__init__()
            self.prompts = []

        def run_task(self, workspace, workspace_root, prompt, model=None, agent=None, max_cost_usd=None):
            self.called = True
            self.prompts.append(prompt)
            output = workspace / "repaired.txt"
            if len(self.prompts) == 1:
                output.write_text("first attempt incomplete\n", encoding="utf-8")
                return SimpleNamespace(returncode=1, stdout="test failed", stderr="missing result",
                                       cost_usd=None, cost_source="no_provider_usage", proxy_request_count=0)
            assert "bounded repair attempt" in prompt
            assert "missing result" in prompt
            output.write_text("second attempt repaired\n", encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="tests pass", stderr="", cost_usd=None,
                                   cost_source="no_provider_usage", proxy_request_count=0)

    executor = RetryExecutor()
    budget = BudgetController(db, 10, 70, 90, 5)
    orchestrator = TaskOrchestrator(db, workspace_root, SimpleNamespace(max_parallel_agents=1, opencode_reserve_usd=0.1), budget, executor)
    result = orchestrator.run_ready(project, reserve_usd=0.1, max_tasks=1, max_retries=1)
    assert len(result) == 1
    assert result[0]["status"] == "completed"
    assert result[0]["attempt_count"] == 2
    assert len(executor.prompts) == 2
    assert result[0]["git_checkpoint"]
    assert (workspace_root / project / "repaired.txt").read_text(encoding="utf-8") == "second attempt repaired\n"
    with db.connect() as conn:
        events = conn.execute("SELECT COUNT(*) FROM events WHERE project_id=? AND event_type='task_finished'", (project,)).fetchone()[0]
    assert events == 2


def test_retry_attempts_share_one_total_task_budget_cap(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project = service.init_project("retry-budget-cap")
    task = service.create_plan(project)[0]

    class CostingExecutor(FakeOpenCode):
        def __init__(self):
            super().__init__()
            self.caps = []
            self.attempts = 0

        def run_task(self, workspace, workspace_root, prompt, model=None, agent=None, max_cost_usd=None):
            self.caps.append(max_cost_usd)
            self.attempts += 1
            (workspace / "attempt.txt").write_text(str(self.attempts), encoding="utf-8")
            return SimpleNamespace(returncode=1 if self.attempts == 1 else 0,
                                   stdout="retry" if self.attempts == 1 else "done", stderr="",
                                   cost_usd=0.08 if self.attempts == 1 else 0.02,
                                   cost_source="provider_reported", proxy_request_count=1)

    executor = CostingExecutor()
    budget = BudgetController(db, 10, 70, 90, 5)
    orchestrator = TaskOrchestrator(db, workspace_root,
                                    SimpleNamespace(max_parallel_agents=1, opencode_reserve_usd=0.1),
                                    budget, executor)
    result = orchestrator.run_ready(project, reserve_usd=0.1, max_tasks=1, max_retries=1)
    assert result[0]["status"] == "completed"
    assert executor.caps == pytest.approx([0.1, 0.02])
    assert budget.status().spent_usd == pytest.approx(0.1)
    with db.connect() as conn:
        row = conn.execute("SELECT status FROM tasks WHERE id=?", (result[0]["task_id"],)).fetchone()
    assert row["status"] == "completed"


def test_run_ready_does_not_retry_when_provider_usage_is_unknown(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project = service.init_project("unknown-usage-stop", None)
    service.create_plan(project)

    class UnknownUsageExecutor(FakeOpenCode):
        def __init__(self):
            super().__init__()
            self.calls = 0
        def run_task(self, *args, **kwargs):
            self.calls += 1
            return SimpleNamespace(returncode=1, stdout="incomplete", stderr="usage unavailable",
                                   cost_usd=None, cost_source="usage_unknown_reservation_retained",
                                   proxy_request_count=1)

    executor = UnknownUsageExecutor()
    budget = BudgetController(db, 10, 70, 90, 5)
    orchestrator = TaskOrchestrator(db, workspace_root, SimpleNamespace(max_parallel_agents=1), budget, executor)
    result = orchestrator.run_ready(project, reserve_usd=0.1, max_tasks=1, max_retries=3)
    assert len(result) == 1
    assert result[0]["status"] == "failed"
    assert result[0]["attempt_count"] == 1
    assert executor.calls == 1
    assert budget.status().reserved_usd == pytest.approx(0.1)


def test_parallel_runner_honors_cooperative_stop_before_starting_a_batch(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    workspace_root = tmp_path / "workspace"
    service = CompanyService(db, workspace_root)
    project = service.init_project("parallel-stop-before-start", None)
    service.create_plan(project)
    budget = BudgetController(db, 10, 70, 90, 5)
    executor = FakeOpenCode()
    orchestrator = TaskOrchestrator(
        db, workspace_root, SimpleNamespace(max_parallel_agents=2, opencode_reserve_usd=0.1), budget, executor
    )

    result = orchestrator.run_parallel_ready(
        project, reserve_usd=0.1, max_tasks=4, max_workers=2, should_stop=lambda: True
    )

    assert result == []
    assert executor.called is False
    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM tasks WHERE project_id=? AND status='planned'", (project,)).fetchone()[0] > 0
```
