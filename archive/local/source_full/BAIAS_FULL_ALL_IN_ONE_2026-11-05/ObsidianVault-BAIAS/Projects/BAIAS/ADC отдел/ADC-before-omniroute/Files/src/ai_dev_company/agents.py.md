---
project: "ADC-before-omniroute"
file: "src/ai_dev_company/agents.py"
lang: "python"
size: 2913
lines: 56
mtime: "2026-10-26T10:56:26.000Z"
sha256: 96e4cc5c84f8a642
tags:
  - project/ADC-before-omniroute
  - lang/python
generated: true
---
# src/ai_dev_company/agents.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `src/ai_dev_company/agents.py`

```python
"""Role registry for the orchestrator; unknown roles are registered conservatively."""
from dataclasses import dataclass
import re


@dataclass(frozen=True)
class AgentDefinition:
    role: str
    purpose: str
    can_edit_files: bool = False
    can_run_commands: bool = False
    can_use_external_services: bool = False


BUILTIN_AGENTS = {
    "ceo": AgentDefinition("ceo", "Plan work and surface decisions that require user approval"),
    "project_analyst": AgentDefinition("project_analyst", "Extract requirements, assumptions, and acceptance criteria", True, False),
    "architect": AgentDefinition("architect", "Design modules, interfaces, and security boundaries", True, False),
    "developer": AgentDefinition("developer", "Implement code within the isolated project workspace", True, True),
    "qa": AgentDefinition("qa", "Design and run approved quality checks", False, True),
    "integration_engineer": AgentDefinition("integration_engineer", "Integrate approved external APIs with provenance", True, True, True),
    "devops": AgentDefinition("devops", "Packaging, deployability, backups and operations", True, True),
    "reviewer": AgentDefinition("reviewer", "Independent review and handoff report"),
    "security_engineer": AgentDefinition("security_engineer", "Review security boundaries, threats, and least-privilege requirements"),
    "test_engineer": AgentDefinition("test_engineer", "Write focused tests and verify behavior", True, True),
    "release_manager": AgentDefinition("release_manager", "Prepare release notes and verify a release candidate without deploying", True, True),
    "documentation_writer": AgentDefinition("documentation_writer", "Create and maintain project documentation", True, False),
    "b2b_researcher": AgentDefinition("b2b_researcher", "Assess lead evidence and fit; do not scrape restricted sources"),
    "sales_writer": AgentDefinition("sales_writer", "Prepare human-reviewed outreach drafts; cannot send messages"),
}


class AgentRegistry:
    def __init__(self):
        self._agents = dict(BUILTIN_AGENTS)

    @staticmethod
    def _role_name(role: str) -> str:
        candidate = re.sub(r"[^a-zA-Z0-9_-]+", "_", role.strip().lower()).strip("_")
        if not candidate:
            raise ValueError("Agent role cannot be empty")
        return candidate[:64]

    def get(self, role: str) -> AgentDefinition:
        key = self._role_name(role)
        if key not in self._agents:
            # New roles are dynamic, but least-privilege by default.
            self._agents[key] = AgentDefinition(key, f"Constrained agent role: {key}; tools require explicit configuration")
        return self._agents[key]

    def ensure_roles(self, roles) -> list[AgentDefinition]:
        return [self.get(role) for role in sorted(set(roles))]

    def list(self) -> list[AgentDefinition]:
        return [self._agents[k] for k in sorted(self._agents)]
```
