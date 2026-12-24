# E-CIE FastAPI Backend & Merchant SaaS Architecture

> **Phase 2 Deliverable** — Backend architecture specification, directory layout, module responsibilities, dependency list, environment configuration strategy, and application initialization design.  
> **Note:** No business logic is migrated in Phase 2. The existing Streamlit app ([`app/streamlit_app.py`](../app/streamlit_app.py)) remains fully operational until Phase 10.

---

## 1. Architectural Principles

- **Modular monolith with strict separation of concerns:**
  `HTTP Request → Middleware → API Route / Web Route → Controller → Service → DB / ML Artifact`
- **Backend independent from frontend:** Every UI screen consumes `/api/v1/*` JSON REST APIs (or shares the exact same service layer). Replacing Jinja2 with a SPA/mobile app later requires zero backend changes.
- **No Streamlit imports outside `app/streamlit_app.py`:** All new modules under `app/` must remain 100% Streamlit-free.
- **Multi-tenant security by design:** Dedicated `merchant_accounts` and `auth_sessions` tables (separate from Amazon's reviewer `users` table), RBAC (`merchant` vs `admin`), and server-side `store_id` scoping (`403 Forbidden` on cross-store access).
- **Dual-mode analytics support:** Live PostgreSQL (`ecie_fastapi_db`) for warehouse queries/auth/sessions, with optional CSV/JSON snapshot fallback for CI or offline containers.
- **Reuse existing `src/` & `models/`:** Offline training/ingestion scripts (`src/`) and serialized artifacts (`models/`) remain at the repo root.
- **Honest metrics only:** No fabricated revenue, order, or transaction figures; every metric reflects real E-CIE data.

---

## 2. Request Flow Diagram

```mermaid
flowchart LR
    C["Browser / API Client"] --> MW["Middleware<br/>(CORS, Security Headers,<br/>Request Logging, Rate Limit)"]
    MW --> API["app/api/v1/endpoints/*<br/>(REST Routes + Pydantic Validation)"]
    MW --> WEB["app/web/routes.py<br/>(Jinja2 HTML Shell Routes)"]
    API --> DEPS["Auth / RBAC / DB Dependencies<br/>(get_db, get_current_user, require_role)"]
    API --> CTRL["app/controllers/*<br/>(HTTP Orchestration)"]
    CTRL --> SVC["app/services/*<br/>(Pure Business Logic)"]
    WEB --> TPL["app/templates/* + app/static/*<br/>(Jinja2 + Fetch + Plotly.js)"]
    SVC --> DB[("PostgreSQL: ecie_fastapi_db<br/>via SQLAlchemy + Alembic")]
    SVC --> ML["models/*.joblib<br/>(Loaded once in lifespan)"]
    SVC --> SNAP["data/*.csv & *.json<br/>(Optional snapshot fallback)"]
```

---

## 3. Proposed Directory Structure & Module Responsibilities

```text
E-CIE/
├── alembic/                        # Database migration environment (Phase 4)
│   └── versions/                   # Non-destructive baseline + auth/schema migrations
├── app/
│   ├── __init__.py                 # Application package marker
│   ├── streamlit_app.py            # Legacy Streamlit UI (retained untouched until Phase 10)
│   ├── main.py                     # (Phase 3) FastAPI app factory, lifespan, router mounting
│   ├── core/                       # Cross-cutting infrastructure (zero business logic)
│   │   ├── __init__.py
│   │   ├── config.py               # (Phase 3) Pydantic Settings wrapping .env & src.config
│   │   ├── logging.py              # (Phase 3) Structured logging setup
│   │   ├── exceptions.py           # (Phase 3) App exception classes & JSON/HTML handlers
│   │   └── security.py             # (Phase 5/8) Password hashing, opaque tokens, CSRF helpers
│   ├── db/                         # SQLAlchemy configuration & ORM models (Phase 4)
│   │   ├── __init__.py
│   │   ├── base.py                 # DeclarativeBase + metadata registry for Alembic
│   │   ├── session.py              # Engine, SessionLocal, get_db() transaction dependency
│   │   └── models.py               # Existing 5 tables + merchant_accounts + auth_sessions
│   ├── schemas/                    # Pydantic v2 request/response contracts (Phase 5)
│   │   ├── __init__.py
│   │   ├── common.py               # ErrorResponse, HealthResponse, PaginationMeta
│   │   ├── auth.py                 # LoginRequest, UserResponse, ChangePasswordRequest
│   │   ├── analytics.py            # DashboardKPIs, VoCResponse, ProductMatrix, TrendsResponse
│   │   ├── sentiment.py            # AnalyzeRequest, AnalyzeResponse, XAISpan, PresetItem
│   │   ├── audit.py                # AuditBatchResponse, AuditSummary, AuditRow
│   │   └── recommendation.py       # RecommendRequest, RecommendResponse, ProductCard
│   ├── utils/                      # Stateless reusable helpers
│   │   ├── __init__.py
│   │   ├── text_preprocessing.py   # (Phase 6) Extracted expand_contractions + normalization
│   │   ├── file_validation.py      # (Phase 6/8) Extension/MIME/size checks & CSV formula guard
│   │   └── pagination.py           # (Phase 5) Shared pagination helpers
│   ├── services/                   # Pure business logic (zero FastAPI / HTTP / Streamlit imports)
│   │   ├── __init__.py
│   │   ├── auth_service.py         # (Phase 5) Authenticate, session create/verify/revoke, password update
│   │   ├── analytics_service.py    # (Phase 6) Store-scoped KPIs, VoC, Hero/At-Risk, benchmarks, trends
│   │   ├── sentiment_service.py    # (Phase 6) Single inference + structured JSON XAI attribution
│   │   ├── audit_service.py        # (Phase 6) CSV/TSV/XLSX parsing, batch predict, safe CSV export
│   │   └── recommender_service.py  # (Phase 6) RecommenderEngine + Smart Business Ranking + filtering
│   ├── controllers/                # Thin HTTP orchestration between routes and services
│   │   ├── __init__.py
│   │   ├── auth_controller.py      # (Phase 5) Cookie/session binding & redirects
│   │   ├── analytics_controller.py # (Phase 6) Scope enforcement & response shaping
│   │   ├── sentiment_controller.py # (Phase 6) Presets & XAI analysis orchestration
│   │   ├── audit_controller.py     # (Phase 6) Upload parsing & streaming CSV responses
│   │   └── recommender_controller.py # (Phase 6) Query validation & ranking orchestration
│   ├── api/                        # Versioned REST API layer
│   │   ├── __init__.py
│   │   └── v1/
│   │       ├── __init__.py
│   │       ├── deps.py             # (Phase 3/5) get_db, get_current_user, require_role, get_store_scope
│   │       ├── router.py           # (Phase 3) Aggregates all v1 routers under /api/v1
│   │       └── endpoints/
│   │           ├── __init__.py
│   │           ├── health.py       # (Phase 3) GET /health, /api/v1/health, /api/v1/health/ready
│   │           ├── auth.py         # (Phase 5) login, logout, me, change-password
│   │           ├── analytics.py    # (Phase 5/6) dashboard, voice-of-customer, products, benchmarks, trends
│   │           ├── admin.py        # (Phase 5/6) admin/overview, admin/stores (role=admin)
│   │           ├── sentiment.py    # (Phase 5/6) presets, analyze
│   │           ├── audit.py        # (Phase 5/6) sample, batch, export
│   │           └── recommendations.py # (Phase 5/6) catalog, query
│   ├── middleware/                 # Request/response middleware (Phase 3 & 8)
│   │   ├── __init__.py
│   │   ├── request_logging.py      # Request ID, method, path, status, duration (ms)
│   │   ├── security_headers.py     # X-Content-Type-Options, X-Frame-Options, Referrer-Policy, CSP
│   │   └── rate_limit.py           # Login & inference rate limiting (Phase 8)
│   ├── web/                        # Jinja2 server-rendered page routes (Phase 7)
│   │   ├── __init__.py
│   │   └── routes.py               # /login, /dashboard, /voice-of-customer, /products, /analytics,
│   │                               # /admin/overview, /reviews/analyze, /reviews/bulk-audit,
│   │                               # /recommender, /profile, /settings
│   ├── templates/                  # Jinja2 templates (Phase 7)
│   │   ├── layouts/                # base.html (SaaS shell), auth.html (login shell)
│   │   ├── partials/               # sidebar, topbar, kpi_card, confirm_modal, states
│   │   └── pages/                  # One template per dedicated page
│   └── static/                     # Frontend static assets (Phase 7)
│       ├── css/                    # Design tokens, sidebar, cards, responsive layout
│       ├── js/pages/               # Shared fetch/modal helpers + per-page Plotly.js scripts
│       └── img/                    # Logo emblem SVG
├── data/                           # Tracked snapshots + gitignored raw CSVs
├── models/                         # Pre-trained ML artifacts (.joblib)
├── scripts/                        # Existing CLI utilities + future seed_merchants.py (Phase 5)
├── sql/                            # Original PostgreSQL DDL reference (schema.sql)
├── src/                            # Reusable offline ML training & ingestion modules
└── tests/                          # Automated Pytest suite
    ├── test_pipeline.py            # Existing security, text-cleaning, sentiment & DB tests (kept)
    ├── test_recommender.py         # Existing recommender tests (kept)
    ├── unit/                       # (Phase 9) Service, preprocessing, security unit tests
    ├── integration/                # (Phase 9) SQLAlchemy, Alembic & snapshot fallback tests
    └── api/                        # (Phase 3–9) FastAPI TestClient endpoint & RBAC tests
```

---

## 4. Application Initialization Design (Target for Phase 3)

`app/main.py` will expose a `create_app() -> FastAPI` factory and a module-level `app = create_app()` for Uvicorn (`uvicorn app.main:app --host 127.0.0.1 --port 8000`).

Startup/shutdown lifecycle (`@asynccontextmanager def lifespan(app: FastAPI)`):
1. **Configure logging** (`app.core.logging.configure_logging`) using `LOG_LEVEL` and `APP_ENV`.
2. **Initialize settings** (`app.core.config.get_settings`) — fail fast on invalid config (e.g., missing `SECRET_KEY` in `production`).
3. **Initialize DB engine lazily** — never crash startup if PostgreSQL is temporarily unavailable; `/api/v1/health/ready` reports DB status accurately.
4. **Preload ML artifacts into `app.state` (Phase 6)** — load `sentiment_pipeline.joblib` and `recommender.joblib` **once** at startup (not per request), with graceful degraded-status reporting if a file is missing.
5. **Mount middleware** (order: request logging → security headers → CORS → optional rate limiting).
6. **Register centralized exception handlers** — JSON `{ "error": { "code", "message", "details", "request_id" } }` for `/api/v1/*`, clean HTML error template / login redirect for web routes.
7. **Mount routers & static files** — `/static`, root `/health`, `/api/v1/*`, and web routes (`app/web/routes.py`).
8. **Graceful shutdown** — dispose SQLAlchemy engine pool and clear cached resources.

---

## 5. Environment Configuration Strategy

Configuration is centralized in `app/core/config.py` using **`pydantic-settings`** (`BaseSettings`), reading from `.env` and process environment variables:

| Group | Variables | Strategy |
|---|---|---|
| **Application** | `APP_NAME`, `APP_ENV` (`development`/`testing`/`production`), `DEBUG`, `LOG_LEVEL`, `API_V1_PREFIX` | Safe dev defaults; strict validation in `production` |
| **Server** | `HOST` (`127.0.0.1` local default), `PORT` (`8000`) | Avoid binding `0.0.0.0` outside containers |
| **Database** | `DB_USER`, `DB_PASS`, `DB_HOST`, `DB_PORT`, `DB_NAME` (`ecie_fastapi_db`), optional `DATABASE_URL` | Reuses existing `.env` naming (never legacy `POSTGRES_*` vars) |
| **Data Mode** | `ANALYTICS_DATA_MODE` (`auto` / `database` / `snapshot`) | `auto` uses DB with CSV/JSON fallback for offline/CI |
| **Security & Auth** | `SECRET_KEY`, `SESSION_COOKIE_NAME`, `SESSION_TTL_HOURS`, `COOKIE_SECURE`, `CORS_ORIGINS` | Never hardcoded in repo; `COOKIE_SECURE=true` in `production` |
| **Uploads** | `MAX_UPLOAD_MB` (`10`), `MAX_BATCH_ROWS` (`50000`) | Enforced in service/endpoint layer (Phase 6 & 8) |
| **ML & Paths** | `DATA_DIR`, `MODELS_DIR`, `MLFLOW_TRACKING_URI`, `MLFLOW_EXPERIMENT_NAME` | Reuse existing `src.config` path resolution |

- **`.env`**: Local secrets (gitignored, permissions `chmod 600 .env`).
- **`.env.example`**: Tracked template with placeholders only (no real credentials).
- **Tests**: Override via env vars / FastAPI `app.dependency_overrides` so tests never touch production data or mutate `ecie_fastapi_db` unexpectedly.

---

## 6. Dependency List & Migration Plan

### Currently Installed in Isolated `.venv` (via `requirements.txt`)
| Group | Packages | Status |
|---|---|---|
| **FastAPI & Web** | `fastapi>=0.115.0`, `uvicorn[standard]>=0.32.0`, `pydantic>=2.9.0`, `pydantic-settings>=2.6.0`, `jinja2>=3.1.4`, `python-multipart>=0.0.12` | Installed |
| **Database & Migrations** | `SQLAlchemy>=2.0.0`, `alembic>=1.14.0`, `psycopg2-binary>=2.9.9` | Installed |
| **ML & Data** | `pandas>=2.2.0`, `numpy>=1.26.0`, `scikit-learn>=1.4.0`, `joblib>=1.3.2`, `scipy>=1.11.0`, `openpyxl>=3.1.0`, `matplotlib>=3.8.0`, `mlflow>=2.10.0` | Installed |
| **Config & Testing** | `python-dotenv>=1.0.0`, `pytest>=7.4.0`, `httpx>=0.27.0` | Installed |
| **Legacy (keep until Phase 10)** | `streamlit>=1.30.0`, `plotly>=7.0.0` *(UI charts will use Plotly.js client-side in Phase 7)* | Installed |

### Planned Additions (Install Only When Needed)
- **Phase 5 (Auth):** `bcrypt` (or `argon2-cffi`) for salted password hashing.
- **Phase 8 (Rate Limiting):** `slowapi` (or lightweight in-memory limiter if preferred).

### Planned Removals (Phase 10 Only)
- Remove `streamlit` (and `.streamlit/config.toml`) once all 4 views + SaaS pages are verified.
- Optionally remove Python `plotly` if no server-side script uses it.

---

## 7. Dedicated SaaS Route Map (Reference for Phases 5–7)

| HTML Page Route | Primary API Endpoint(s) | Access |
|---|---|---|
| `/login` | `POST /api/v1/auth/login` | Public |
| `/dashboard` | `GET /api/v1/analytics/dashboard` | `merchant`, `admin` |
| `/voice-of-customer` | `GET /api/v1/analytics/voice-of-customer` | `merchant`, `admin` |
| `/products` | `GET /api/v1/analytics/products` | `merchant`, `admin` |
| `/analytics` | `GET /api/v1/analytics/benchmarks`, `/trends` | `merchant`, `admin` |
| `/admin/overview` | `GET /api/v1/admin/overview`, `/stores` | `admin` only |
| `/reviews/analyze` | `GET /api/v1/sentiment/presets`, `POST /api/v1/sentiment/analyze` | `merchant`, `admin` |
| `/reviews/bulk-audit` | `GET /api/v1/audit/sample`, `POST /api/v1/audit/batch`, `POST /api/v1/audit/export` | `merchant`, `admin` |
| `/recommender` | `GET /api/v1/recommendations/catalog`, `POST /api/v1/recommendations/query` | `merchant`, `admin` |
| `/profile` | `GET /api/v1/auth/me` | `merchant`, `admin` |
| `/settings` | `POST /api/v1/auth/change-password`, `POST /api/v1/auth/logout` | `merchant`, `admin` |
