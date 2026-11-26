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