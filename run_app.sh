#!/usr/bin/env bash
# ==============================================================================
# Enterprise E-Commerce Intelligence Engine (E-CIE)
# One-Click Offline Application Launcher
# ==============================================================================

set -e

# Change directory to project root
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

echo "============================================================"
echo "🚀 Starting E-Commerce Intelligence Engine (E-CIE)..."
echo "============================================================"

# 1. Determine active working Python environment (prefer this project's isolated .venv)
PYTHON_BIN=""
if [ -f ".venv/bin/python" ] && .venv/bin/python -c "import streamlit" 2>/dev/null; then
    PYTHON_BIN=".venv/bin/python"
elif [ -f ".venv/bin/python3" ] && .venv/bin/python3 -c "import streamlit" 2>/dev/null; then
    PYTHON_BIN=".venv/bin/python3"
elif command -v python3 >/dev/null 2>&1 && [ -z "$VIRTUAL_ENV" ]; then
    echo "📦 Setting up isolated local virtual environment (.venv)..."
    python3 -m venv .venv
    echo "⬇️  Installing required packages (one-time setup, takes ~30-60s)..."
    .venv/bin/python -m pip install --upgrade pip
    .venv/bin/python -m pip install -r requirements.txt
    PYTHON_BIN=".venv/bin/python"
    echo "✅ Setup complete!"
elif [ -n "$VIRTUAL_ENV" ] && python -c "import streamlit" 2>/dev/null; then
    PYTHON_BIN="python"
else
    echo "❌ Could not find or create an isolated .venv with required packages."
    exit 1
fi

# 2. Check PostgreSQL connection
echo "🔍 Checking database connection..."
"$PYTHON_BIN" -c "
import psycopg2
from src.config import DB_NAME, DB_USER, DB_PASS, DB_HOST, DB_PORT
try:
    conn = psycopg2.connect(
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASS,
        host=DB_HOST,
        port=DB_PORT,
    )
    print('   🟢 PostgreSQL Database: Connected & Ready!')
    conn.close()
except Exception as e:
    print('   🟡 Warning: Database connection check:', e)
"

# 3. Launch Streamlit Web Application
echo ""
echo "============================================================"
echo "🌐 Launching Web App on: http://localhost:8501"
echo "   Press Ctrl + C in this terminal to stop the app."
echo "============================================================"
echo ""

"$PYTHON_BIN" -m streamlit run app/streamlit_app.py --server.port=8501 --server.address=0.0.0.0
