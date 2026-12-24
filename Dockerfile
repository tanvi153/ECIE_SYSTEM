FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MALLOC_ARENA_MAX=2 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    NUMBA_DISABLE_JIT=1 \
    PORT=8000

WORKDIR /app

# Install minimal OS dependency for container healthcheck
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Create non-root runtime user
RUN groupadd --gid 1000 appgroup && useradd --uid 1000 --gid appgroup --shell /bin/bash --create-home appuser

# Install slim production runtime dependencies only (no mlflow/matplotlib/pytest)
COPY requirements-deploy.txt .
RUN pip install --no-cache-dir -r requirements-deploy.txt

# Copy runtime application code, migrations, required ML models, and snapshots only
COPY alembic.ini ./
COPY alembic/ ./alembic/
COPY app/ ./app/
COPY models/sentiment_pipeline.joblib models/recommender.joblib ./models/
COPY data/seller_catalog_performance.csv data/seller_sample_feedback.json ./data/
COPY data/powerbi/master_unified_report.csv data/powerbi/price_vs_rating_catalog.csv ./data/powerbi/

RUN chown -R appuser:appgroup /app
USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=25s --retries=3 \
    CMD sh -c 'curl --fail "http://127.0.0.1:${PORT:-8000}/health" || exit 1'

# Strictly 1 worker to fit comfortably inside Render Free 512 MB RAM
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1 --proxy-headers --forwarded-allow-ips='*'"]
