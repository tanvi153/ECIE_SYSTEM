# Enterprise E-Commerce Intelligence Engine (E-CIE)

[![Python](https://img.shields.io/badge/Python-3.12%2B-blue.svg)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com)
[![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0%2B-D71F00.svg)](https://sqlalchemy.org)
[![Alembic](https://img.shields.io/badge/Alembic-Migrations-6BA81E.svg)](https://alembic.sqlalchemy.org)
[![Scikit-Learn](https://img.shields.io/badge/scikit--learn-1.4%2B-orange.svg)](https://scikit-learn.org)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)](https://docker.com)
[![Tests](https://img.shields.io/badge/Tests-82%20Passed-brightgreen.svg)](tests/)

A unified **Three-Role Multi-Portal E-Commerce Intelligence Platform** built with **FastAPI**, **REST APIs (`/api/v1`)**, **Pydantic v2**, **SQLAlchemy 2.x**, **Alembic**, **Jinja2**, **Plotly.js**, and **scikit-learn**, powered by **3.1M Amazon Reviews** and **952K products**.

---

## Three Role-Based Portals

Every account authenticates into one unified platform and is redirected automatically to its own role-isolated dashboard. Backend authorization is enforced independently on every API and HTML route.

### 1. Platform Administrator (`ADMIN` → `/admin/dashboard`)
Marketplace-level intelligence across all 25 monitored flagship brands (**no merchant AI tools exposed**).
- `/admin/dashboard` — Marketplace KPIs, brand NSS comparison, category rating bars, yearly rating trends, top & underperforming brand leaderboards.
- `/admin/stores` — Searchable, sortable directory of all 25 storefronts with multi-select compare (2–5 stores).
- `/admin/stores/compare` — Side-by-side comparison table, NSS/positive% chart, price-tier rating chart.
- `/admin/stores/{store_id}` — Storefront deep-dive (KPIs, vs. platform benchmarks, hero & at-risk products).
- `/admin/analytics` — Review volume, 100% stacked category sentiment, price-range analysis, rating ranking.
- `/admin/catalog` — Cross-brand hero (`≥3.8★`), standard, and at-risk (`≤3.0★`) health breakdown.
- `/admin/trends` — Filterable yearly rating trajectories and category sentiment distribution.
- `/admin/settings` — Admin account summary, password change, revocable sessions.

### 2. Merchant Portal (`MERCHANT` → `/merchant/dashboard`)
Storefront-scoped BI & AI tooling (strictly locked to the merchant's assigned `store_id`; cross-store queries return `403`).
- `/merchant/dashboard` — Store KPIs, sentiment split, benchmark comparison, dissatisfied feedback feed, quick actions.
- `/merchant/voice-of-customer` — Pain/strength drivers, labeled illustrative advisories, negative customer feedback feed.
- `/merchant/products` — Hero (`≥3.8★`) vs At-Risk (`≤3.0★`) matrix, price vs. rating scatter, tier-filtered paginated catalog.
- `/merchant/analytics` — Competitor benchmarks, price-tier satisfaction, category sentiment, longitudinal trends.
- `/merchant/reviews/analyze` — Real-time sentiment inference + XSS-safe XAI token attribution highlights & driver charts.
- `/merchant/reviews/bulk-audit` — Drag-and-drop `.csv`/`.tsv`/`.xlsx` upload (10 MB / 50k row guardrails), 25-row sample audit, formula-injection-safe CSV export.
- `/merchant/recommender` — 60,000-product catalog search & Smart Business Ranking (`0.65 * sim + 0.25 * rating/5 + 0.10 * log_pop`) vs. pure semantic similarity.
- `/merchant/profile` & `/merchant/settings` — Storefront assignment, password updates, session management.

### 3. Individual Customer Portal (`CUSTOMER` → `/customer/home`)
Consumer-facing product discovery and review research with self-service registration (`/register`). Zero merchant or admin analytics exposed.
- `/customer/home` — Prominent search bar, popular categories, Hero Product Recommendations, and Top-Rated Products.
- `/customer/explore` — Search, category, min rating, price range, sort, and paginated browsing across 25,000 reviewed products.
- `/customer/analysis` & `/customer/products/{parent_asin}` — Live indexed PostgreSQL review analysis on `ecie_fastapi_db` (`reviews` + `review_text`) showing rating, sentiment split bar, verified-purchase %, extracted praise/complaint themes, representative real positive & critical review excerpts, and clear historical-data disclaimers.
- `/customer/recommendations` & `/customer/products/{parent_asin}/alternatives` — Hero alternative recommendations ranked by relevance, rating, sentiment, and review volume, with side-by-side comparison table and transparent `"Why recommended"` reasons.
- `/customer/profile` & `/customer/settings` — Personal shopper profile, password updates, session management.

*(Legacy merchant URLs `/dashboard`, `/voice-of-customer`, `/products`, `/analytics`, `/reviews/*`, `/recommender` and `/admin/overview` return RBAC-checked `302` redirects to their canonical portal routes.)*

---

## Security & Architecture

- **Authentication & Sessions:** Dedicated `accounts` and `auth_sessions` tables (strictly separate from Amazon's `users` reviewer table). Salted `bcrypt` hashing (`rounds=12`), opaque SHA-256 hashed server-side session tokens, `HttpOnly` `SameSite=Lax` cookies (plus `Authorization: Bearer` support), and per-session revocation scoped to owner.
- **Role Constraints at DB Level:** Alembic `0003_three_role_accounts` enforces `ck_accounts_valid_role` (`ADMIN`, `MERCHANT`, `CUSTOMER`) and `ck_accounts_role_store_scope` (`MERCHANT` requires `store_id`; `ADMIN`/`CUSTOMER` require `store_id IS NULL`).
- **Registration Hardening:** `POST /api/v1/auth/register` uses `extra="forbid"` (blocks injected `role`/`store_id` with `422`), forces `CUSTOMER` role, and is rate-limited.
- **Middleware & XSS Safety:** `X-Request-ID`, security headers (`CSP`, `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, `HSTS` on HTTPS, `no-store` on `/api/v1/auth/*`), CSRF origin check on cookie mutations, sliding-window rate limiting, centralized error JSON envelope, Jinja2 auto-escaping, and zero `.innerHTML` in `app/static/js/`.

```text
app/
├── main.py                      # FastAPI factory, lifespan (DB pool + ML registry), middleware
├── core/                        # config, roles (ADMIN/MERCHANT/CUSTOMER), logging, security, exceptions
├── db/                          # SQLAlchemy DeclarativeBase, session pool, ORM models
├── schemas/                     # Pydantic v2 DTOs (common, auth, analytics, admin, customer, sentiment, audit, recommendation)
├── utils/                       # text_preprocessing, file_validation
├── services/                    # Pure business logic (auth, ml_registry, analytics, admin, customer, sentiment, audit, recommender)
├── controllers/                 # HTTP orchestration layer
├── api/v1/                      # REST routes (/api/v1/{health,auth,analytics,admin,customer,sentiment,audit,recommendations})
├── middleware/                  # request_logging, security_headers, rate_limit, csrf
├── web/routes.py                # Jinja2 HTML portal routes & RBAC redirects
├── templates/                   # layouts/ (admin, merchant, customer), partials/, pages/
└── static/                      # css/app.css, js/app.js, js/pages/*.js, img/logo.svg
alembic/                         # Non-destructive migrations (head: 0003_three_role_accounts)
scripts/                         # seed_merchants.py, check_health.py, export_powerbi.py
src/                             # Offline ML training & PostgreSQL ingestion pipelines
models/                          # Serialized sentiment_pipeline.joblib & recommender.joblib
tests/                           # 82 Pytest tests (unit, integration, API, RBAC matrix, security, web, regression)
```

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

### 3. Apply Database Migrations
```bash
alembic upgrade head
alembic current
```

### 4. Seed Admin & Merchant Accounts
Passwords are read safely from environment variables or interactive prompts (never hardcoded):
```bash
python scripts/seed_merchants.py --all-stores
```
Customers register directly at `http://127.0.0.1:8000/register`.

### 5. Run the Server
```bash
./run_app.sh
# or directly:
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- **Sign In / Register:** `http://127.0.0.1:8000/login` · `http://127.0.0.1:8000/register`
- **Swagger UI / ReDoc:** `http://127.0.0.1:8000/docs` · `http://127.0.0.1:8000/redoc`
- **Health / Readiness:** `http://127.0.0.1:8000/health` · `http://127.0.0.1:8000/api/v1/health/ready`

---

## Database Summary (`ecie_fastapi_db`)

| Table / View | Rows | Purpose |
|---|---|---|
| `stores` | 500 | Merchant/storefront entities |
| `users` | 228,120 | Amazon reviewer profiles (distinct from login accounts) |
| `products` | 952,468 | Product catalog |
| `reviews` / `review_text` | 3,100,000 each | Ratings, flags, timestamps, titles, review text |
| `accounts` | Managed via Alembic | Unified login accounts (`ADMIN`, `MERCHANT`, `CUSTOMER`) |
| `auth_sessions` | Managed via Alembic | Revocable SHA-256 hashed server-side sessions |
| `v_cleaned_reviews`, `v_powerbi_*` | 4 views | Pre-aggregated analytical views |

---

## ML Model Transparency

Detailed experiment history and confusion matrices: [`docs/results.md`](docs/results.md).
- **Active serialized model (`models/sentiment_pipeline.joblib`):** **2-class** (`negative`, `positive`) TF-IDF + `SGDClassifier(loss="modified_huber")` retrained on 500k balanced reviews in `scikit-learn 1.10.0` (**97.02%** holdout test accuracy, `0.9702` Macro F1, `1.46%` train-test gap, logged to MLflow; the raw CSV contains no 3-star reviews).
- **Historical 3-class benchmark (`experiments/mlflow.db`):** `TFIDF_SGD_3Class_Stratified` achieved **74.84%** test accuracy (Macro F1: `0.7456`) on balanced 1–5★ data.
- **Recommender (`models/recommender.joblib`):** Content-based TF-IDF (1–2 n-grams, 100k features) + sparse cosine `NearestNeighbors` over **60,000 products**, enhanced with Smart Business Ranking.

---

## Testing & Verification

```bash
# Run full automated suite (82 tests)
pytest -v tests/

# System & API diagnostics
python scripts/check_health.py
```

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

## Documentation & Deployment

- **Architecture Notes:** [`docs/architecture.md`](docs/architecture.md)
- **ML Experiment Results & Transparency:** [`docs/results.md`](docs/results.md)
- **Production Deployment Checklist & Screenshot Guide:** [`docs/deployment.md`](docs/deployment.md)
- **Portal Screenshots:** Place browser captures in [`docs/screenshots/`](docs/screenshots/) (see guide in `docs/deployment.md`).

---

## License & Academic Context

- **Author:** Tanvi Singla
- **Project:** Enterprise E-Commerce Intelligence Engine (E-CIE) — B.Tech Computer Science & Engineering
- **License:** MIT
