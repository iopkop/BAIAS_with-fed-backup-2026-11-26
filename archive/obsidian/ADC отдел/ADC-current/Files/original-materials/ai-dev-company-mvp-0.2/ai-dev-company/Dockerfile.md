---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/Dockerfile"
lang: "docker"
size: 333
lines: 12
mtime: "2026-10-26T10:24:48.000Z"
sha256: e0fb421b298e5e11
tags:
  - project/ADC-current
  - lang/docker
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/Dockerfile

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/Dockerfile`

```docker
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir ".[pdf]"
RUN useradd --create-home --uid 10001 appuser
USER appuser
ENV ADC_DATA_DIR=/data ADC_WORKSPACE_DIR=/workspace
VOLUME ["/data", "/workspace"]
ENTRYPOINT ["adc"]
```
