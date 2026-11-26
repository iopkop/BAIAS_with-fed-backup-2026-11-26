---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/planner.py"
lang: "python"
size: 2360
lines: 26
mtime: "2026-10-26T10:24:48.000Z"
sha256: f00c2386dc69fe8d
tags:
  - project/ADC-current
  - lang/python
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/planner.py

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/src/ai_dev_company/planner.py`

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class PlannedTask:
    title: str
    description: str
    role: str
    risk: str = "low"

def plan_project(name: str, spec_text: str) -> list[PlannedTask]:
    if not spec_text.strip():
        raise ValueError("Specification text is empty")
    lower = spec_text.lower()
    tasks = [
        PlannedTask("Изучить требования и критерии приёмки", "Выделить требования, ограничения, критерии готовности и открытые вопросы.", "project_analyst"),
        PlannedTask("Подготовить архитектуру MVP", "Предложить модули, контракты, схему данных и безопасные границы исполнения.", "architect", "medium"),
        PlannedTask("Создать каркас приложения", "Реализовать структуру проекта, конфигурацию, журналирование и базовые тесты.", "developer"),
        PlannedTask("Настроить проверки качества", "Добавить автоматические тесты и статические проверки.", "qa"),
    ]
    if any(k in lower for k in ("crm", "lead", "клиент", "лид", "контакт")):
        tasks.append(PlannedTask("Спроектировать интеграцию источника лидов и CRM", "Описать адаптер источника, дедупликацию, оценку лидов и экспорт; не отправлять сообщения автоматически.", "integration_engineer", "medium"))
    if any(k in lower for k in ("backup", "резерв", "restore", "восстанов")):
        tasks.append(PlannedTask("Добавить резервное копирование", "Документировать резервное копирование и проверку восстановления на тестовом окружении.", "devops", "medium"))
    tasks.append(PlannedTask("Провести независимое ревью и подготовить передачу", "Проверить критерии приёмки, риски и инструкции запуска.", "reviewer", "medium"))
    return tasks
```
