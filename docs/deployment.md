# E-CIE Deployment & Production Checklist

This guide covers moving the unified three-role **E-CIE** FastAPI platform from local development to a production server.

---

## 1. Environment Configuration (`.env`)

Never commit `.env` to Git and keep file permissions restricted:

```bash
cp .env.example .env
chmod 600 .env
```

Required production overrides:

| Variable | Recommended Production Value | Why |
|---|---|---|
| `APP_ENV` | `production` | Enables strict startup validation (requires `SECRET_KEY`) |
| `DEBUG` | `false` | Disables debug output |
| `SECRET_KEY` | Output of `python -c "import secrets; print(secrets.token_urlsafe(48))"` | Required in production |
| `COOKIE_SECURE` | `true` | Marks session cookie `Secure` and enables `HSTS` |
| `CORS_ORIGINS` | `https://your-domain.com` | Blocks untrusted cross-origin requests |
| `DB_NAME` | `ecie_fastapi_db` | Dedicated database isolated from legacy projects |
| `ANALYTICS_DATA_MODE` | `auto` (or `database`) | Enables live indexed PostgreSQL queries |
| `RATE_LIMIT_ENABLED` | `true` | Protects `/api/v1/auth/login` and `/api/v1/auth/register` |

---

## 2. Database & Migrations

Always apply schema migrations non-destructively before starting new app containers:

```bash
alembic upgrade head
alembic current    # Expected: 0003_three_role_accounts
```

Recommended PostgreSQL backup command:

```bash
pg_dump -Fc -U "$DB_USER" -d "$DB_NAME" -f "backup_$(date +%Y%m%d).dump"
```

---

## 3. Rotate Seeded Passwords

Before exposing the server publicly:
1. Sign in to the Admin and Merchant accounts and change their initial seeded passwords under **Account Settings**.
2. Alternatively, reset passwords via `scripts/seed_merchants.py` using secure environment variables (never command-line literals or Git commits).

---

## 4. Running Behind HTTPS

### Option A: Docker Compose

```bash
docker compose up --build -d
```

The Dockerfile runs as non-root `appuser`, listens on port `8000`, and checks `/health`.

### Option B: Direct Uvicorn (Multi-Worker)

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4 --proxy-headers --forwarded-allow-ips="*"
```

### Nginx Reverse Proxy Snippet

```nginx
server {
    listen 443 ssl http2;
    server_name your-domain.com;

    client_max_body_size 12m;   # Allows 10 MB bulk review uploads

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

---

## 5. Health & Monitoring Probes

- **Liveness:** `GET /health` → `200 {"status": "ok"}`
- **Readiness:** `GET /api/v1/health/ready` → verifies PostgreSQL connectivity, `sentiment_pipeline.joblib`, and `recommender.joblib`
- **Logs:** Structured JSON-friendly request timing with `X-Request-ID` correlation

---

## 6. Capturing Screenshots for Your CV / README

Open `http://127.0.0.1:8000` in your browser and save clean full-width captures (`1440×900`) into `docs/screenshots/`:

1. `docs/screenshots/admin_dashboard.png` — Sign in as `admin`, open `/admin/dashboard`
2. `docs/screenshots/admin_store_compare.png` — Compare 2–3 brands at `/admin/stores/compare`
3. `docs/screenshots/merchant_dashboard.png` — Sign in as `anker_direct`, open `/merchant/dashboard`
4. `docs/screenshots/merchant_xai.png` — Analyze a sample review at `/merchant/reviews/analyze`
5. `docs/screenshots/customer_home.png` — Sign in as a customer, open `/customer/home`
6. `docs/screenshots/customer_product_analysis.png` — Open `/customer/products/B01G8JO5F2`
7. `docs/screenshots/customer_alternatives.png` — Open `/customer/recommendations?asin=B01G8JO5F2`

Once saved, embed them in `README.md` with standard Markdown (`![Admin Dashboard](docs/screenshots/admin_dashboard.png)`).

---

## 7. Enabling GitHub Actions CI

If you want automated Pytest checks on every push/PR, grant your GitHub token the **`workflow`** scope and add a standard `.github/workflows/ci.yml` running `pytest -v tests/` against Python 3.12+ (mocking or spinning up a PostgreSQL service container).
