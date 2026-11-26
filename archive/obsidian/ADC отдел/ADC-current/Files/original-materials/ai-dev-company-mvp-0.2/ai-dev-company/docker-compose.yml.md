---
project: "ADC-current"
file: "original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docker-compose.yml"
lang: "yaml"
size: 397
lines: 20
mtime: "2026-10-26T10:24:48.000Z"
sha256: 77669ce215d48b7d
tags:
  - project/ADC-current
  - lang/yaml
generated: true
---
# original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docker-compose.yml

> Проект: [[Projects/BAIAS/ADC отдел/ADC-current/_Index|ADC-current]] · Структура: [[Projects/BAIAS/ADC отдел/ADC-current/Structure|Structure]] · Файл: `original-materials/ai-dev-company-mvp-0.2/ai-dev-company/docker-compose.yml`

```yaml
services:
  adc:
    build: .
    user: "10001:10001"
    env_file: [.env]
    environment:
      ADC_DATA_DIR: /data
      ADC_WORKSPACE_DIR: /workspace
    volumes:
      - adc_data:/data
      - ./workspace:/workspace
    read_only: true
    tmpfs:
      - /tmp:size=64m,noexec,nosuid
    security_opt: [no-new-privileges:true]
    cap_drop: [ALL]
    profiles: ["manual"]
volumes:
  adc_data:
```
