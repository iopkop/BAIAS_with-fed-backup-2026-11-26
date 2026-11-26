---
project: "ADC-before-omniroute"
file: "pyproject.toml"
lang: "toml"
size: 852
lines: 32
mtime: "2026-10-29T20:47:34.000Z"
sha256: 015f4e17881585ef
tags:
  - project/ADC-before-omniroute
  - lang/toml
generated: true
---
# pyproject.toml

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `pyproject.toml`

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "ai-dev-company"
version = "0.5.0"
description = "Safety-first AI development orchestrator"
readme = "README.md"
requires-python = ">=3.11"
dependencies = []

[project.optional-dependencies]
dev = ["pytest>=8.0"]
pdf = ["pypdf>=5.0,<7"]
gui = ["fastapi>=0.115,<1", "uvicorn>=0.30,<1", "python-multipart>=0.0.9,<1", "pypdf>=5.0,<7"]
all = ["pytest>=8.0", "fastapi>=0.115,<1", "uvicorn>=0.30,<1", "python-multipart>=0.0.9,<1", "pypdf>=5.0,<7"]

[project.scripts]
adc = "ai_dev_company.cli:main"
adc-gui = "ai_dev_company.webapp:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
ai_dev_company = ["web/*.html", "web/*.css", "web/*.js"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["src"]
```
