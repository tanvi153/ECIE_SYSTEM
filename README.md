# Enterprise E-Commerce Intelligence Engine (E-CIE)

[![Python](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0%2B-D71F00.svg)](https://sqlalchemy.org)
[![Alembic](https://img.shields.io/badge/Alembic-Migrations-6BA81E.svg)](https://alembic.sqlalchemy.org)
[![Scikit-Learn](https://img.shields.io/badge/scikit--learn-1.4%2B-orange.svg)](https://scikit-learn.org)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)](https://docker.com)
[![Tests](https://img.shields.io/badge/Tests-65%20Passed-brightgreen.svg)](tests/)

A production-style **multi-tenant Merchant SaaS Intelligence Platform** built with **FastAPI**, **REST APIs (`/api/v1`)**, **Pydantic v2**, **SQLAlchemy 2.x**, **Alembic**, **Jinja2**, **Plotly.js**, and **scikit-learn**, serving insights over **3.1M Amazon Reviews** and **952K products**.

---

## Key Capabilities

1. **Merchant SaaS Authentication & Multi-Tenant RBAC**
   - Dedicated `merchant_accounts` and revocable `auth_sessions` tables (strictly separated from Amazon's reviewer `users` table).
   - Salted `bcrypt` password hashing (`rounds=12`), opaque SHA-256 hashed server-side session tokens, `HttpOnly` `SameSite=Lax` cookies (plus `Authorization: Bearer` support).
   - Roles: **`merchant`** (strictly scoped to own `store_id`; `403` on cross-store access) and **`admin`** (global marketplace overview across all 25 flagship brands).
   - Password change revokes all other active sessions; per-session revocation supported in `/settings`.
2. **Dedicated Merchant Dashboard Pages (Jinja2 + Plotly.js)**
   - `/login` — Sign in with safe relative redirect validation.
   - `/dashboard` — Personalized KPI overview (Total Reviews, Store Rating, Net Sentiment Score, Dissatisfied Alert), sentiment split, benchmark comparison, dissatisfied feedback preview, quick actions.
   - `/voice-of-customer` — Pain/strength drivers, labeled illustrative advisories, negative customer feedback feed.
   - `/products` — Hero (`≥3.8★`) vs At-Risk (`≤3.0★`) matrix, Price vs Rating scatter chart, tier-filtered paginated catalog.
   - `/analytics` — Competitor benchmarks, price-tier satisfaction, normalized category sentiment, and 2012–2023 yearly rating trends.
   - `/admin/overview` — Admin-only multi-store analytics & searchable storefront directory.
   - `/reviews/analyze` — Real-time sentiment inference + safe DOM-rendered Explainable AI (XAI) token highlights & driver bar charts.
   - `/reviews/bulk-audit` — Drag-and-drop `.csv`/`.tsv`/`.xlsx` upload (10 MB / 50k row guardrails), 1-click 25 sample reviews, auto text-column detection, filtering, and formula-injection-safe CSV export.
   - `/recommender` — Full **60,000-product** searchable catalog & natural-language recommender with **Smart Business Ranking** (`0.65 * sim + 0.25 * rating/5 + 0.10 * log_pop`) vs raw semantic similarity.
   - `/profile` & `/settings` — Account identity, storefront scope, password updates, session management.
3. **Security Middleware & Observability**
   - `X-Request-ID` correlation & structured request timing logs.
   - Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `CSP`, `HSTS` on HTTPS, `Cache-Control: no-store` on `/api/v1/auth/*`).
   - Sliding-window rate limiting on login (`10/min`) and inference/upload endpoints (`60/min`).
   - CSRF `Origin` / `Sec-Fetch-Site` protection on cookie-authenticated mutations.
   - Centralized JSON error envelope (`{ "error": { "code", "message", "details", "request_id" } }`) with zero stack-trace leakage.
   - Interactive OpenAPI documentation at `/docs` and `/redoc`.

---

## Architecture

```text
app/
├── main.py                      # FastAPI factory, lifespan (DB pool + ML registry), middleware
├── core/                        # config (pydantic-settings), logging, security (bcrypt), exceptions
├── db/                          # SQLAlchemy DeclarativeBase, session pool, ORM models
├── schemas/                     # Pydantic v2 DTOs (common, auth, analytics, sentiment, audit, recommendation)
├── utils/                       # text_preprocessing, file_validation (upload & CSV formula guard)
├── services/                    # Pure business logic (auth, ml_registry, analytics, sentiment, audit, recommender)
├── controllers/                 # HTTP orchestration layer
├── api/v1/                      # REST routes (/api/v1/*), deps (auth, RBAC, store scope)
├── middleware/                  # request_logging, security_headers, rate_limit, csrf
├── web/routes.py                # Jinja2 HTML page routes
├── templates/                   # layouts/, partials/, pages/ (12 templates)
└── static/                      # css/app.css, js/app.js, js/pages/*.js, img/logo.svg
alembic/                         # Non-destructive baseline + merchant auth migrations
scripts/                         # seed_merchants.py, check_health.py, export_powerbi.py
src/                             # Offline ML training & PostgreSQL ingestion pipelines
models/                          # Serialized sentiment_pipeline.joblib & recommender.joblib
tests/                           # 65 Pytest tests (unit, integration, API, security, web, regression)
```

Full architectural design notes: [`docs/architecture.md`](docs/architecture.md).

---

## Quick Start (Local Development)

### 1. Create an Isolated Virtual Environment
```bash
python3.12 -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 2. Configure Environment Variables
```bash
cp .env.example .env
chmod 600 .env
# Edit .env with your PostgreSQL credentials (DB_NAME=ecie_fastapi_db)
```

### 3. Apply Database Migrations (Non-Destructive)
```bash
alembic upgrade head
alembic current
```

### 4. Seed Admin & Merchant Accounts
Passwords are read safely from env vars or interactive prompts (never hardcoded):
```bash
python scripts/seed_merchants.py --all-stores
```

### 5. Run the Server
```bash
./run_app.sh
# or directly:
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- **Merchant Dashboard:** `http://127.0.0.1:8000/login`
- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Health / Readiness:** `http://127.0.0.1:8000/health` · `http://127.0.0.1:8000/api/v1/health/ready`

---

## Database Summary (`ecie_fastapi_db`)

| Table / View | Rows | Purpose |
|---|---|---|
| `stores` | 500 | Merchant/storefront entities |
| `users` | 228,120 | Amazon reviewer profiles (distinct from merchant logins) |
| `products` | 952,468 | Product catalog |
| `reviews` / `review_text` | 3,100,000 each | Ratings, flags, timestamps, titles, review text |
| `merchant_accounts` | Managed via Alembic | SaaS login accounts (`merchant` / `admin`) |
| `auth_sessions` | Managed via Alembic | Revocable SHA-256 hashed server-side sessions |
| `v_cleaned_reviews`, `v_powerbi_*` | 4 views | Pre-aggregated analytical views |

---

## ML Model Transparency

Detailed experiment history and confusion matrices: [`docs/results.md`](docs/results.md).
- **Active serialized model (`models/sentiment_pipeline.joblib`):** **2-class** (`negative`, `positive`) TF-IDF + `SGDClassifier(loss="modified_huber")` trained on 500k balanced reviews from the full 3.1M corpus (**98.31%** holdout accuracy; the raw CSV contains no 3-star reviews).
- **Historical 3-class benchmark (`experiments/mlflow.db`):** `TFIDF_SGD_3Class_Stratified` achieved **74.84%** test accuracy (Macro F1: `0.7456`) on balanced 1–5★ data — documented honestly against earlier keyword-filtered runs (`99.94%`).
- **Recommender (`models/recommender.joblib`):** Content-based TF-IDF (1–2 n-grams, 100k features) + sparse cosine `NearestNeighbors` over **60,000 products**, enhanced with Smart Business Ranking.

---

## Testing & Verification

```bash
# Run full automated suite (65 tests)
pytest -v tests/

# System & API diagnostics
python scripts/check_health.py
```

Test coverage spans:
- **Unit & Parity:** preprocessing, sentiment/XAI spans, CSV/TSV/XLSX audit, formula neutralization, recommender ranking, Pydantic v2 boundaries, `bcrypt` hashing, open-redirect safety.
- **Integration & Regression:** direct output parity against legacy `src/models/predict.py` & `src/recommender.py`, SQLAlchemy ORM round-trip/rollback/cascade, live `ecie_fastapi_db` preservation, zero `streamlit` imports / `.innerHTML` static guards.
- **API, Auth & Security:** full login/logout/session/password lifecycle, `401`/`403` RBAC & cross-store tenant isolation, `404`/`413`/`422`/`429`/`500`/`503` error envelopes, security headers, CSRF origin guard, CORS, all 12 Jinja2 pages.

---

## Docker

```bash
docker build -t ecie-fastapi .
docker run -p 8000:8000 --env-file .env ecie-fastapi
# or with Docker Compose:
docker compose up --build
```
The container runs as a non-root user (`appuser`) on port `8000` with a `/health` readiness check.

---

## License & Academic Context

- **Author:** Tanvi Singla
- **Project:** Enterprise E-Commerce Intelligence Engine (E-CIE) — B.Tech Computer Science & Engineering
- **License:** MIT
