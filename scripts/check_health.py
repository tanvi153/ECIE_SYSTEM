#!/usr/bin/env python3
"""
System Health & Diagnostics Script for E-CIE.
Verifies PostgreSQL database, ML sentiment pipeline, and recommender models.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import (
    DB_HOST,
    DB_NAME,
    DB_PASS,
    DB_PORT,
    DB_USER,
    RECOMMENDER_MODEL_PATH,
    SENTIMENT_PIPELINE_PATH,
)


def check_all() -> int:
    print("=" * 60)
    print("🔍 E-CIE SYSTEM HEALTH & PRE-VIVA DIAGNOSTICS")
    print("=" * 60)

    issues = []

    # 1. Check PostgreSQL
    print("1. Checking PostgreSQL Database...")
    try:
        import psycopg2
        conn = psycopg2.connect(
            dbname=DB_NAME,
            user=DB_USER,
            password=DB_PASS,
            host=DB_HOST,
            port=DB_PORT,
        )
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM reviews;")
        review_count = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM products;")
        prod_count = cur.fetchone()[0]
        conn.close()
        print(f"   🟢 PostgreSQL: ACTIVE & HEALTHY on {DB_HOST}:{DB_PORT}")
        print(f"      - Reviews Warehouse: {review_count:,} rows")
        print(f"      - Product Entities:  {prod_count:,} rows")
    except Exception as e:
        issues.append(f"PostgreSQL: {e}")
        print(f"   🔴 PostgreSQL Error: {e}")

    # 2. Check Sentiment Model
    print("\n2. Checking NLP Sentiment Model...")
    if SENTIMENT_PIPELINE_PATH.exists():
        import joblib
        pipeline = joblib.load(SENTIMENT_PIPELINE_PATH)
        pred = pipeline.predict(["The headphones are fantastic and battery lasts forever!"])[0]
        classes = list(getattr(pipeline, "classes_", []))
        print(f"   🟢 Sentiment Model: READY ({SENTIMENT_PIPELINE_PATH.stat().st_size / (1024*1024):.1f} MB)")
        print(f"      - Classes: {classes}")
        print(f"      - Test Prediction Verification: '{pred}'")
    else:
        issues.append(f"Sentiment model missing at {SENTIMENT_PIPELINE_PATH}")
        print(f"   🔴 Sentiment Model NOT found at {SENTIMENT_PIPELINE_PATH}")

    # 3. Check Recommender Model
    print("\n3. Checking Product Recommender...")
    if RECOMMENDER_MODEL_PATH.exists():
        print(f"   🟢 Recommender Index: READY ({RECOMMENDER_MODEL_PATH.stat().st_size / (1024*1024):.1f} MB)")
    else:
        issues.append(f"Recommender missing at {RECOMMENDER_MODEL_PATH}")
        print(f"   🔴 Recommender NOT found at {RECOMMENDER_MODEL_PATH}")

    # 4. Check Web App
    print("\n4. Checking Streamlit Web Dashboard...")
    try:
        import urllib.request
        resp = urllib.request.urlopen("http://localhost:8501/_stcore/health", timeout=3)
        if resp.status == 200:
            print("   🟢 Streamlit Web App: RUNNING on http://localhost:8501")
    except Exception:
        print("   🟡 Streamlit Web App is not running right now.")
        print("      Run: ./run_app.sh  (or: streamlit run app/streamlit_app.py)")

    print("=" * 60)
    if issues:
        print(f"⚠️  Completed with {len(issues)} issue(s):")
        for item in issues:
            print(f"   - {item}")
        print("=" * 60)
        return 1

    print("All core engine modules are verified!")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(check_all())
