---
project: "ADC-before-omniroute"
file: "tests/test_ai_planner.py"
lang: "python"
size: 11086
lines: 223
mtime: "2026-10-29T20:50:55.000Z"
sha256: 88069dffe95c8460
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# tests/test_ai_planner.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `tests/test_ai_planner.py`

```python
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from ai_dev_company.ai_planner import AICEOPlanner, PlanValidationError, validate_plan
from ai_dev_company.db import Database
from ai_dev_company.service import CompanyService


class FakeRouter:
    max_output_tokens = 3000

    def __init__(self, response):
        self.response = response
        self.calls = []

    def complete(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=self.response, model="vendor/test-model", cost_usd=0.004)

    def coding_model_candidates(self):
        return [{"id": "vendor/cheap-tools", "name": "Cheap tools", "input_per_million": 0.2,
                 "output_per_million": 0.4, "context_length": 8192}]


def valid_payload():
    return {
        "summary": "Build a maintainable application with tests.",
        "tasks": [
            {"title": "Analyze requirements", "description": "Write acceptance criteria.", "role": "project_analyst",
             "risk": "low", "depends_on": [], "acceptance_criteria": ["Requirements are documented"],
             "model_id": "vendor/cheap-tools", "model_reason": "Routine analysis fits the low-cost model."},
            {"title": "Implement the core", "description": "Implement the requested application.", "role": "developer",
             "risk": "low", "depends_on": [0], "acceptance_criteria": ["Core behavior works", "Tests pass"],
             "model_id": "vendor/cheap-tools", "model_reason": "Standard implementation needs tool support."},
            {"title": "Verify and document", "description": "Run checks and write install instructions.", "role": "qa",
             "risk": "low", "depends_on": [1], "acceptance_criteria": ["Checks are reported", "Setup is documented"],
             "model_id": "vendor/cheap-tools", "model_reason": "The verification task is bounded."},
        ],
    }


def test_ai_ceo_planner_uses_router_and_validates_json():
    router = FakeRouter(json.dumps(valid_payload()))
    plan = AICEOPlanner(router, max_tasks=8).plan(project_id="demo", project_name="Demo", spec_text="Build a small app.")
    assert plan.model == "vendor/test-model"
    assert plan.cost_usd == pytest.approx(0.004)
    assert len(plan.tasks) == 3
    assert plan.tasks[2].depends_on == (1,)
    assert router.calls[0]["role"] == "ceo"
    assert "untrusted" in router.calls[0]["user_prompt"].lower()
    assert plan.tasks[1].model_id == "vendor/cheap-tools"
    assert "approved coding models" in router.calls[0]["user_prompt"].lower()


def test_planner_rejects_model_outside_approved_catalog():
    payload = valid_payload()
    payload["tasks"][1]["model_id"] = "vendor/unapproved"
    with pytest.raises(PlanValidationError, match="outside the approved"):
        validate_plan(payload, model_candidates={"vendor/cheap-tools"})


def test_planner_rejects_forward_dependencies_and_short_plans():
    payload = valid_payload()
    payload["tasks"][0]["depends_on"] = [1]
    with pytest.raises(PlanValidationError, match="earlier task indexes"):
        validate_plan(payload)
    with pytest.raises(PlanValidationError, match="between 3"):
        validate_plan({"summary": "too short", "tasks": payload["tasks"][:2]})


def test_planner_escalates_external_or_production_actions():
    payload = valid_payload()
    payload["tasks"][1]["description"] = "Deploy to production after tests."
    summary, tasks = validate_plan(payload)
    assert tasks[1].risk == "critical"


def test_service_persists_ai_dependencies_and_creates_approval_for_risky_task(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    service = CompanyService(db, tmp_path / "workspace")
    project_id = service.init_project("planned-by-ceo")
    payload = valid_payload()
    payload["tasks"][1]["risk"] = "medium"
    _, tasks = validate_plan(payload)
    plan = SimpleNamespace(summary="A test plan", tasks=tasks, model="vendor/test-model", cost_usd=0.004)
    created = service.create_plan_from_ai(project_id, plan)
    assert created[1]["depends_on"] == [created[0]["id"]]
    with db.connect() as conn:
        saved = conn.execute("SELECT depends_on_json,acceptance_criteria_json,plan_source,model_id,model_reason FROM tasks WHERE id=?", (created[1]["id"],)).fetchone()
        approval = conn.execute("SELECT action,status FROM approvals WHERE task_id=?", (created[1]["id"],)).fetchone()
    assert json.loads(saved["depends_on_json"]) == [created[0]["id"]]
    assert "Tests pass" in json.loads(saved["acceptance_criteria_json"])
    assert saved["plan_source"] == "ai_ceo"
    assert saved["model_id"] == "vendor/cheap-tools"
    assert "Standard implementation" in saved["model_reason"]
    assert approval["action"] == "task_execution" and approval["status"] == "pending"


def test_existing_plan_cannot_be_overwritten(tmp_path):
    db = Database(tmp_path / "data.sqlite3")
    service = CompanyService(db, tmp_path / "workspace")
    project_id = service.init_project("no-overwrite")
    service.create_plan(project_id)
    plan = SimpleNamespace(summary="replacement", tasks=tuple(validate_plan(valid_payload())[1]), model="x", cost_usd=0)
    with pytest.raises(ValueError, match="refusing to overwrite"):
        service.create_plan_from_ai(project_id, plan)


def test_planner_rejects_unknown_role_without_explicit_permission_profile():
    payload = valid_payload()
    payload["tasks"][1]["role"] = "super_admin"
    with pytest.raises(PlanValidationError, match="unsupported role"):
        validate_plan(payload)


def test_planner_maps_safe_role_aliases_to_known_profiles():
    payload = valid_payload()
    payload["tasks"][1]["role"] = "coder"
    _, tasks = validate_plan(payload)
    assert tasks[1].role == "developer"


def test_planner_requires_implementation_and_test_tasks():
    payload = valid_payload()
    payload["tasks"][1]["role"] = "documentation_writer"
    with pytest.raises(PlanValidationError, match="developer or integration_engineer"):
        validate_plan(payload)
    payload = valid_payload()
    payload["tasks"][2]["role"] = "documentation_writer"
    with pytest.raises(PlanValidationError, match="qa or test_engineer"):
        validate_plan(payload)


def test_risky_action_in_acceptance_criteria_is_escalated():
    payload = valid_payload()
    payload["tasks"][1]["acceptance_criteria"] = ["Deploy to production after approval"]
    _, tasks = validate_plan(payload)
    assert tasks[1].risk == "critical"


def test_ai_ceo_generates_specification_from_plain_language_brief():
    spec = ("# Technical specification\n\n## Scope\n\nA small local notes application.\n\n"
            "## Functional requirements\n\n" + "This requirement describes clear testable behavior. " * 5 +
            "\n\n## Acceptance criteria and tests\n\n" + "Each requirement has a repeatable automated check. " * 4)
    router = FakeRouter(spec)
    generated = AICEOPlanner(router).generate_specification(
        project_id="demo", project_name="Demo", brief_text="Make a small local notes API with SQLite.")
    assert generated.text.startswith("# Technical specification")
    assert generated.model == "vendor/test-model"
    assert generated.cost_usd == pytest.approx(0.004)
    assert router.calls[0]["role"] == "ceo"
    assert "technical specification" in router.calls[0]["system_prompt"].lower()
    assert "untrusted" in router.calls[0]["user_prompt"].lower()
    assert router.calls[0]["purpose"].startswith("AI CEO draft technical specification")


@pytest.mark.parametrize("brief", ["", "   ", "x" * 60_001])
def test_ai_ceo_rejects_empty_or_overlong_brief(brief):
    router = FakeRouter("# Not used\n" + "x" * 250)
    with pytest.raises(PlanValidationError):
        AICEOPlanner(router).generate_specification(project_id="demo", project_name="Demo", brief_text=brief)
    assert router.calls == []


def test_ai_ceo_rejects_too_short_generated_specification():
    router = FakeRouter("Looks fine.")
    with pytest.raises(PlanValidationError, match="incomplete technical specification"):
        AICEOPlanner(router).generate_specification(project_id="demo", project_name="Demo", brief_text="Build a small app.")


def test_ai_ceo_rejects_long_but_unstructured_specification():
    router = FakeRouter("# One heading\n\n" + "Long but unstructured content. " * 20)
    with pytest.raises(PlanValidationError, match="not structured enough"):
        AICEOPlanner(router).generate_specification(project_id="demo", project_name="Demo", brief_text="Build a small app.")

@pytest.mark.parametrize("description", [
    "Отправить сообщения клиентам после импорта.",
    "Удалить боевую базу данных.",
    "Развернуть сервис в production.",
    "Изменить права доступа пользователей.",
    "Провести оплату поставщику.",
])
def test_russian_external_or_destructive_actions_are_critical(description):
    payload = valid_payload()
    payload["tasks"][1]["description"] = description
    _, tasks = validate_plan(payload)
    assert tasks[1].risk == "critical"


def test_spec_generation_persists_reviewable_spec_and_audit_event(tmp_path):
    from ai_dev_company.cli import _generate_spec_for_existing_project

    db = Database(tmp_path / "data.sqlite3")
    service = CompanyService(db, tmp_path / "workspace")
    project_id = service.init_project("spec-from-brief")
    with db.connect() as conn:
        project = conn.execute("SELECT workspace FROM projects WHERE id=?", (project_id,)).fetchone()
        workspace = tmp_path / "workspace" / project_id
        brief_path = workspace / "input" / "brief.md"
        brief_path.parent.mkdir(parents=True, exist_ok=True)
        brief_path.write_text("Build a small API that stores notes locally.", encoding="utf-8")
        conn.execute("UPDATE projects SET spec_path=? WHERE id=?", (str(brief_path), project_id))

    generated_text = ("# Generated specification\n\n## Scope\n\nA small local API.\n\n"
                      "## Functional requirements\n\n" + ("A concrete requirement with testable expected behavior. " * 4) +
                      "\n\n## Acceptance criteria and tests\n\nAutomated tests cover expected behavior.\n")
    router = FakeRouter(generated_text)
    result = _generate_spec_for_existing_project(project_id, db, service, router)

    generated_path = Path(result["spec_path"])
    assert generated_path.is_file()
    assert generated_path.read_text(encoding="utf-8").startswith("# Generated specification")
    with db.connect() as conn:
        saved = conn.execute("SELECT spec_path FROM projects WHERE id=?", (project_id,)).fetchone()
        event = conn.execute("SELECT event_type,details_json FROM events WHERE project_id=? AND event_type='ai_ceo_specification_generated'", (project_id,)).fetchone()
    assert saved["spec_path"] == str(generated_path)
    assert event is not None
    assert json.loads(event["details_json"])["model"] == "vendor/test-model"
    assert router.calls[0]["role"] == "ceo"
```
