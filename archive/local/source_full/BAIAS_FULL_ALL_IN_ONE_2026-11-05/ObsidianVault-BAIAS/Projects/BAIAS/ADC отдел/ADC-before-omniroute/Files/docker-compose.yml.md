---
project: "ADC-before-omniroute"
file: "docker-compose.yml"
lang: "yaml"
size: 1315
lines: 52
mtime: "2026-10-26T10:51:46.000Z"
sha256: ffaa4f03568b095e
tags:
  - project/ADC-before-omniroute
  - lang/yaml
generated: true
---
# docker-compose.yml

> Проект: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/_Index|ADC-before-omniroute]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-before-omniroute/Structure|Structure]] · Файл: `docker-compose.yml`

```yaml
services:
  adc:
    build:
      context: .
      args:
        APP_UID: ${HOST_UID:-10001}
        APP_GID: ${HOST_GID:-10001}
    user: "${HOST_UID:-10001}:${HOST_GID:-10001}"
    env_file: [.env]
    environment:
      ADC_DATA_DIR: /data
      ADC_WORKSPACE_DIR: /workspace
      ADC_OPENCODE_ENABLED: "${ADC_OPENCODE_ENABLED:-false}"
      ADC_OPENROUTER_ENABLED: "${ADC_OPENROUTER_ENABLED:-false}"
    volumes:
      - adc_data:/data
      - ./workspace:/workspace
    read_only: true
    tmpfs:
      - /tmp:size=64m,noexec,nosuid,nodev
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    profiles: ["manual"]

  tests:
    build:
      context: .
      args:
        APP_UID: ${HOST_UID:-10001}
        APP_GID: ${HOST_GID:-10001}
    user: "${HOST_UID:-10001}:${HOST_GID:-10001}"
    entrypoint: ["pytest"]
    command: ["-q", "-p", "no:cacheprovider"]
    environment:
      ADC_DATA_DIR: /tmp/adc-test-data
      ADC_WORKSPACE_DIR: /tmp/adc-test-workspace
      ADC_OPENCODE_ENABLED: "${ADC_OPENCODE_ENABLED:-false}"
      ADC_OPENROUTER_ENABLED: "${ADC_OPENROUTER_ENABLED:-false}"
    read_only: true
    tmpfs:
      - /tmp:size=256m,noexec,nosuid,nodev
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    profiles: ["test"]

volumes:
  adc_data:
```
