---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/pyproject.toml"
lang: "toml"
size: 558
lines: 27
mtime: "2026-10-26T10:24:48.000Z"
sha256: fb4ccb0818c927c6
tags:
  - project/ADC-current
  - lang/toml
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/pyproject.toml

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "ai-dev-company"
version = "0.2.0"
description = "Safety-first AI development orchestrator"
readme = "README.md"
requires-python = ">=3.11"
dependencies = []

[project.optional-dependencies]
dev = ["pytest>=8.0"]
pdf = ["pypdf>=5.0,<7"]
all = ["pytest>=8.0", "pypdf>=5.0,<7"]

[project.scripts]
adc = "ai_dev_company.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
```
