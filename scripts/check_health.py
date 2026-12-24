#!/usr/bin/env python3
"""
System Health & Diagnostics Script for E-CIE (FastAPI Edition).

Verifies PostgreSQL database, ML sentiment pipeline, recommender index,
and the running FastAPI readiness endpoint.
"""

import json
import sys
from pathlib import Path
import urllib.request

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.config import get_settings


def check_all() -> int:
    settings = get_settings()
    print("=" * 60)
    print("E-CIE SYSTEM HEALTH & DIAGNOSTICS (FastAPI)")
    print("=" * 60)

    issues = []

    # 1. Check PostgreSQL
    print(f"1. Checking PostgreSQL Database ({settings.db_name})...")
    try:
        import psycopg2

        conn = psycopg2.connect(
            dbname=settings.db_name,
            user=settings.db_user,
            password=settings.db_pass,
            host=settings.db_host,
            port=settings.db_port,
        )
        cur = conn.cursor()
        cur.execute("SELECT count(*) FROM reviews;")
        review_count = cur.fetchone()[0]
        cur.execute("SELECT count(*) FROM products;")
        prod_count = cur.fetchone()[0]
        conn.close()
        print(f"   OK: PostgreSQL ACTIVE on {settings.db_host}:{settings.db_port}/{settings.db_name}")
        print(f"      - Reviews Warehouse: {review_count:,} rows")
        print(f"      - Product Entities:  {prod_count:,} rows")
    except Exception as exc:
        issues.append(f"PostgreSQL: {exc}")
        print(f"   ERROR: PostgreSQL: {exc}")

    # 2. Check Sentiment Model
    print("\n2. Checking NLP Sentiment Model...")
    sent_path = settings.sentiment_pipeline_path
    if sent_path.exists():
        import joblib

        pipeline = joblib.load(sent_path)
        pred = pipeline.predict(["The headphones are fantastic and battery lasts forever!"])[0]
        classes = list(getattr(pipeline, "classes_", []))
        print(f"   OK: Sentiment Model READY ({sent_path.stat().st_size / (1024 * 1024):.1f} MB)")
        print(f"      - Classes: {classes}")
        print(f"      - Sample Prediction: '{pred}'")
    else:
        issues.append(f"Sentiment model missing at {sent_path}")
        print(f"   ERROR: Sentiment Model NOT found at {sent_path}")

    # 3. Check Recommender Model
    print("\n3. Checking Product Recommender...")
    rec_path = settings.recommender_model_path
    if rec_path.exists():
        print(f"   OK: Recommender Index READY ({rec_path.stat().st_size / (1024 * 1024):.1f} MB)")
    else:
        issues.append(f"Recommender missing at {rec_path}")
        print(f"   ERROR: Recommender NOT found at {rec_path}")

    # 4. Check FastAPI Server
    url = f"http://{settings.host}:{settings.port}/api/v1/health/ready"
    print(f"\n4. Checking FastAPI Server ({url})...")
    try:
        with urllib.request.urlopen(url, timeout=3) as resp:
            if resp.status == 200:
                body = json.loads(resp.read().decode("utf-8"))
                print(f"   OK: FastAPI RUNNING (status={body.get('status')})")
    except Exception:
        print("   INFO: FastAPI server is not running right now.")
        print("         Run: ./run_app.sh  (or: uvicorn app.main:app --host 127.0.0.1 --port 8000)")

    print("=" * 60)
    if issues:
        print(f"Completed with {len(issues)} issue(s):")
        for item in issues:
            print(f"   - {item}")
        print("=" * 60)
        return 1

    print("All core engine modules are verified!")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(check_all())
