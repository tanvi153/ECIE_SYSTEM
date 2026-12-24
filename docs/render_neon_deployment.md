# E-CIE — Render Free Docker + Neon Free PostgreSQL Deployment Runbook

This guide deploys the full, interactive three-role **E-CIE** platform at **$0/month** using **Render Free Docker Web Service** (`512 MB RAM`, `0.1 CPU`) paired with **Neon Free PostgreSQL** (`0.5 GB` storage), ready to link directly from your **Vercel portfolio**.

---

## 1. Real Memory & CPU Audit (Measured Locally in `.venv`)

Measured on Linux (`VmRSS` steady-state & `VmHWM` peak) with `MALLOC_ARENA_MAX=2 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1`, `LAZY_LOAD_MODELS=true`, and `SINGLE_MODEL_MODE=true`:

| Stage / Feature | Required Data | Measured RSS | Peak HWM | Latency | Render 512 MB Status |
|---|---|---:|---:|---:|---|
| Startup (`LAZY_LOAD_MODELS=true`) | Deferred ML | `202.9 MB` | `202.9 MB` | `3.4 ms` `/health` | **Ready** |
| Admin Dashboard + all 4 snapshots | `4.9 MB` CSV/JSON | `223.7 MB` | `223.9 MB` | `134 ms` | **Supported** |
| Merchant Review Analyzer (XAI) | `sentiment_pipeline` | `381.7 MB` | `419.7 MB` | `2.7 s` load / `~348 ms` | **Supported** |
| Bulk Auditor (`1,000`-row single-pass chunks) | Upload (`≤4 MB` / `5k` rows) | `392.3 MB` | `419.7 MB` | `521 ms` / 5k rows | **Supported** |
| Swap → Product Recommender (60k, `float32`) | `recommender` | `411.1 MB` | `419.7 MB` | `1.27 s` swap / `~26 ms` | **Supported** |
| Swap → Sentiment (evicts recommender) | `sentiment_pipeline` | `408.2 MB` | `460.0 MB` | `1.97 s` swap | **Tight (~52 MB peak buffer)** |
| Customer Home + Analysis + Hero Alts | Snapshot + optional DB slice | `425.2 MB` | `460.0 MB` | `9–29 ms` | **Supported** |

> **Honest Free-Tier Assessment:**
> - Without `SINGLE_MODEL_MODE=true`, loading both ML models together hits **`476.9 MB` RSS** (~35 MB buffer).
> - With **`LAZY_LOAD_MODELS=true` + `SINGLE_MODEL_MODE=true` + `malloc_trim(0)` + `--workers 1`**, steady-state RSS drops to **`203–425 MB`**, with an absolute peak `VmHWM` of **`460 MB`** during model swap (**~52 MB headroom** inside Render Free's `512 MB` limit). Note that Render Free is Python `3.12-slim` (typically slightly lower baseline RSS than local Python `3.14`), and **strictly 1 Uvicorn worker** is mandatory.
> - **Zero-cost fallback if Render ever hits OOM under concurrent traffic:** Deploy the exact same `Dockerfile` to **Hugging Face Spaces (Free Docker, 16 GB RAM)** with `SINGLE_MODEL_MODE=false`.
> - **Do NOT copy the 1.9 GB local DB** — Neon Free caps storage at `0.5 GB`. Keep `ANALYTICS_DATA_MODE=snapshot` and optionally seed 20 real products × 30 real reviews (`< 1 MB`) using `scripts/seed_demo_cloud.py`.

---

## 2. Step 1 — Create Free Neon PostgreSQL Database

1. Sign up at **https://neon.tech** (Free plan, no credit card).
2. Create a project named `ecie-demo` in **AWS US West (Oregon)** (`us-west-2`) to match Render's `oregon` region for lowest latency.
3. Copy the **pooled/direct connection string** and change scheme prefix if needed to `postgresql+psycopg2://...` and keep `?sslmode=require`.
4. From your local machine (inside `.venv`), apply Alembic migrations to Neon:
   ```bash
   DATABASE_URL="postgresql+psycopg2://<user>:<pass>@<host>/neondb?sslmode=require" \
     alembic upgrade head
   ```
5. Seed the 25 stores, fresh demo accounts, and (optionally) 20 real products × 30 real reviews (`< 1 MB` total!) for authentic Customer Product Analysis excerpts:
   ```bash
   DATABASE_URL="postgresql+psycopg2://<neon-url>?sslmode=require" \
     SOURCE_DATABASE_URL="postgresql+psycopg2://<local-ecie_fastapi_db-url>" \
     python scripts/seed_demo_cloud.py --sample-products 20 --reviews-per-product 30
   ```
   Save the generated demo passwords printed once to your terminal.

---

## 3. Step 2 — Local Docker Verification (Run on Your Host Machine)

> *Note: Docker CLI was not installed inside the isolated build sandbox, so run these commands on your host before pushing to Render.*

```bash
docker build -t ecie-render:latest .
docker run --rm -p 8000:8000 --memory=512m \
  -e APP_ENV=production \
  -e SECRET_KEY="$(python3 -c 'import secrets; print(secrets.token_urlsafe(36))')" \
  -e DATABASE_URL="postgresql+psycopg2://<neon-url>?sslmode=require" \
  -e ANALYTICS_DATA_MODE=snapshot \
  -e LAZY_LOAD_MODELS=true \
  -e COOKIE_SECURE=false \
  -e CORS_ORIGINS="http://localhost:8000,http://127.0.0.1:8000" \
  -e MAX_UPLOAD_MB=4 \
  -e MAX_BATCH_ROWS=5000 \
  ecie-render:latest
```

Verify in another terminal:
```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/api/v1/health/ready
docker stats --no-stream
```

Open `http://127.0.0.1:8000/login` and test Admin, Merchant, and Customer portals + logout.

---

## 4. Step 3 — Deploy on Render (Free Docker Web Service)

1. Go to **https://dashboard.render.com** → **New +** → **Blueprint** (or **Web Service**).
2. Connect GitHub repo **`tanvi153/ECIE_SYSTEM`**, branch **`main`**.
3. If using **Blueprint**, Render reads [`render.yaml`](../render.yaml) automatically (`plan: free`, `runtime: docker`, `healthCheckPath: /health`).
4. Set the 3 secret/environment values in Render Dashboard:
   - `DATABASE_URL` = your Neon URL (`postgresql+psycopg2://...?sslmode=require`)
   - `SECRET_KEY` = auto-generated by Render (or 32+ char random string)
   - `CORS_ORIGINS` = `https://<your-service>.onrender.com` *(exact HTTPS origin, no trailing slash)*
5. Keep `plan: Free` — **do not** enable paid instances or paid add-ons.
6. Wait for build + health check (`/health` → `200`). First wake-up after idle takes ~30–60s.

---

## 5. Step 4 — Link from Your Vercel Portfolio

Add an **E-CIE Live Demo** card to your Vercel portfolio pointing to `https://<your-service>.onrender.com/login` with:
- Clear **Demo Credentials** (`demo_admin`, `demo_merchant`, plus `/register` for visitors to create their own Customer account).
- A short honest note: *"Hosted on Render Free tier — first load after inactivity may take ~30–45 seconds to wake up."*

---

## 6. Post-Deployment Checklist

- [ ] `/health` returns `200 {"status":"ok"}`
- [ ] `/api/v1/health/ready` returns `200` with `database`, `sentiment_model`, and `recommender_model` all `ok`
- [ ] `demo_admin` → `/admin/dashboard` loads (no merchant AI tools visible)
- [ ] `demo_merchant` → `/merchant/dashboard`, XAI Analyzer, Bulk Auditor (CSV upload + export), and Recommender all work
- [ ] `demo_customer` (or newly registered user) → `/customer/home`, Explore, Product Analysis (real reviews if seeded), Hero Alternatives work
- [ ] Direct cross-role API calls return `403`
- [ ] Unauthenticated requests redirect to `/login` (`302`) / return `401`
- [ ] Zero secrets committed to Git (`git status`, `git grep` checked)
