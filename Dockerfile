FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PROJECT_CONTROL_DB=/var/data/project_control.sqlite3 \
    PROJECT_CONTROL_REQUIRE_AUTH=true

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libffi-dev libssl-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./requirements-root.txt
COPY ai_project_control/requirements.txt ./requirements-ai.txt
RUN python -m pip install --upgrade pip \
    && pip install -r requirements-root.txt -r requirements-ai.txt

COPY . .

RUN mkdir -p /var/data && useradd --create-home --uid 10001 appuser \
    && chown -R appuser:appuser /app /var/data
USER appuser

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=5)"
CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true", "--browser.gatherUsageStats=false"]
