FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# regressionguard is pinned to a Git revision in pyproject.toml.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates git \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
COPY targets ./targets
COPY prompts ./prompts
RUN python -m pip install --no-cache-dir .

ENV PROMPTOPS_REPO_ROOT=/app \
    PROMPTOPS_GATES_PATH=/app/config/gates.yaml \
    PROMPTOPS_DATABASE_URL=sqlite:////data/promptops.sqlite3 \
    PROMPTOPS_DEMO_MODE=true
EXPOSE 18080
CMD ["uvicorn", "promptops.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "18080"]
