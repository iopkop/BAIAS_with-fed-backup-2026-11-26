---
project: "ADC-current"
file: "Dockerfile"
lang: "docker"
size: 633
lines: 20
mtime: "2026-10-26T10:14:58.000Z"
sha256: e537b34da5324b58
tags:
  - project/ADC-current
  - lang/docker
generated: true
---
# Dockerfile

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `Dockerfile`

```docker
FROM python:3.12-slim
ARG APP_UID=10001
ARG APP_GID=10001
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY tests ./tests
COPY docs ./docs
COPY examples ./examples
RUN pip install --no-cache-dir ".[all]" \
    && groupadd --gid "${APP_GID}" appuser \
    && useradd --create-home --uid "${APP_UID}" --gid appuser appuser \
    && mkdir -p /data /workspace /tmp \
    && chown -R "${APP_UID}:${APP_GID}" /data /workspace /home/appuser
USER appuser
ENV ADC_DATA_DIR=/data ADC_WORKSPACE_DIR=/workspace
VOLUME ["/data", "/workspace"]
ENTRYPOINT ["adc"]
```
