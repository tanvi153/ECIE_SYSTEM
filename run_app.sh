#!/usr/bin/env bash
# ==============================================================================
# Enterprise E-Commerce Intelligence Engine (E-CIE)
# FastAPI + Uvicorn Application Launcher
# ==============================================================================

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8000}"

echo "============================================================"
echo "Starting E-CIE Merchant Intelligence Platform (FastAPI)..."
echo "============================================================"

# 1. Use this project's isolated .venv
PYTHON_BIN=""
if [ -f ".venv/bin/python" ] && .venv/bin/python -c "import fastapi, uvicorn" 2>/dev/null; then
    PYTHON_BIN=".venv/bin/python"
elif [ -f ".venv/bin/python3" ] && .venv/bin/python3 -c "import fastapi, uvicorn" 2>/dev/null; then
    PYTHON_BIN=".venv/bin/python3"
elif command -v python3 >/dev/null 2>&1 && [ -z "$VIRTUAL_ENV" ]; then
    echo "Setting up isolated local virtual environment (.venv)..."
    python3 -m venv .venv
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt
    PYTHON_BIN=".venv/bin/python"
elif [ -n "$VIRTUAL_ENV" ] && python -c "import fastapi, uvicorn" 2>/dev/null; then
    PYTHON_BIN="python"
else
    echo "Error: Could not find or create an isolated .venv with FastAPI/Uvicorn."
    exit 1
fi

# 2. Check PostgreSQL connection
echo "Checking PostgreSQL connection..."
"$PYTHON_BIN" -c "
from app.core.config import get_settings
from app.db.session import check_db_connectivity
s = get_settings()
res = check_db_connectivity()
if res['status'] == 'ok':
    print(f'   PostgreSQL ({s.db_name}): Connected & Ready!')
else:
    print(f'   Warning: Database ({s.db_name}) unavailable ({res}). Analytics snapshot mode remains available.')
"

# 3. Launch FastAPI via Uvicorn
echo ""
echo "============================================================"
echo "Merchant Dashboard: http://${HOST}:${PORT}/login"
echo "API Documentation:  http://${HOST}:${PORT}/docs"
echo "Health Check:       http://${HOST}:${PORT}/api/v1/health/ready"
echo "Press Ctrl + C to stop the server."
echo "============================================================"
echo ""

exec "$PYTHON_BIN" -m uvicorn app.main:app --host "$HOST" --port "$PORT"
