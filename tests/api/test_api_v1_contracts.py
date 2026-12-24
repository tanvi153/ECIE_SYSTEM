"""
Phase 5 Tests: Pydantic v2 Schemas, Auth Lifecycle, RBAC, Tenant Isolation & API v1 Contracts.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.deps import get_db
from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import MerchantAccount, Store
from app.db.session import build_engine
from app.main import create_app


@pytest.fixture()
def api_env():
    """Creates a FastAPI TestClient backed by an isolated in-memory SQLite DB."""
    from sqlalchemy import create_engine

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _enable_fks(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with session_factory() as seed:
        seed.add_all([
            Store(store_id=1, store_name="Anker Direct"),
            Store(store_id=2, store_name="Sony Official"),
        ])
        seed.add_all([
            MerchantAccount(
                username="anker_merchant",
                email="anker@ecie.test",
                full_name="Anker Manager",
                password_hash=hash_password("ValidPass#123"),
                role="MERCHANT",
                store_id=1,
                is_active=True,
            ),
            MerchantAccount(
                username="inactive_merchant",
                email="inactive@ecie.test",
                full_name="Inactive User",
                password_hash=hash_password("ValidPass#123"),
                role="MERCHANT",
                store_id=2,
                is_active=False,
            ),
            MerchantAccount(
                username="platform_admin",
                email="admin@ecie.test",
                full_name="Platform Admin",
                password_hash=hash_password("AdminPass#123"),
                role="ADMIN",
                store_id=None,
                is_active=True,
            ),
        ])
        seed.commit()

    settings = Settings(
        app_env="testing",
        debug=False,
        analytics_data_mode="snapshot",
        database_url_override="sqlite:///:memory:",
        cookie_secure=False,
    )
    app = create_app(settings=settings)

    def _override_get_db():
        db = session_factory()
        try:
            yield db
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client, session_factory
    app.dependency_overrides.clear()
    engine.dispose()


def _login(client: TestClient, identifier: str, password: str):
    return client.post("/api/v1/auth/login", json={"identifier": identifier, "password": password})


def test_login_sets_httponly_cookie_and_returns_profile(api_env):
    client, _ = api_env
    resp = _login(client, "anker@ecie.test", "ValidPass#123")
    assert resp.status_code == 200
    body = resp.json()
    assert body["redirect_to"] == "/merchant/dashboard"
    assert body["user"]["username"] == "anker_merchant"
    assert body["user"]["store_id"] == 1
    assert body["user"]["store_name"] == "Anker Direct"
    assert "password_hash" not in resp.text
    set_cookie = resp.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "anker@ecie.test"


def test_invalid_login_and_inactive_account(api_env):
    client, _ = api_env
    assert _login(client, "anker_merchant", "WrongPass!").status_code == 401
    assert _login(client, "unknown_user", "WrongPass!").status_code == 401
    assert _login(client, "inactive_merchant", "ValidPass#123").status_code == 403


def test_logout_revokes_session(api_env):
    client, _ = api_env
    assert _login(client, "anker_merchant", "ValidPass#123").status_code == 200
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_sessions_listing_and_change_password_revokes_other_sessions(api_env):
    client, _ = api_env
    # First session
    r1 = _login(client, "anker_merchant", "ValidPass#123")
    assert r1.status_code == 200
    token1 = client.cookies.get("ecie_session")

    # Second session
    client.cookies.clear()
    r2 = _login(client, "anker_merchant", "ValidPass#123")
    assert r2.status_code == 200

    sessions = client.get("/api/v1/auth/sessions").json()
    assert len(sessions) == 2
    assert sum(1 for s in sessions if s["is_current"]) == 1

    # Reject wrong current password & same password
    assert client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "bad-password", "new_password": "NewStrongPass#456"},
    ).status_code == 401
    assert client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "ValidPass#123", "new_password": "ValidPass#123"},
    ).status_code == 409

    # Valid password change keeps current session, revokes token1
    assert client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "ValidPass#123", "new_password": "NewStrongPass#456"},
    ).status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200
    client.cookies.clear()
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token1}"}).status_code == 401


def test_unauthenticated_requests_return_401(api_env):
    client, _ = api_env
    for method, path in [
        ("GET", "/api/v1/auth/me"),
        ("GET", "/api/v1/analytics/dashboard"),
        ("GET", "/api/v1/analytics/products"),
        ("GET", "/api/v1/admin/overview"),
        ("GET", "/api/v1/sentiment/presets"),
        ("GET", "/api/v1/audit/sample"),
        ("GET", "/api/v1/recommendations/catalog"),
    ]:
        assert client.request(method, path).status_code == 401, f"{method} {path} should require auth"


def test_rbac_and_store_tenant_isolation(api_env):
    client, _ = api_env
    _login(client, "anker_merchant", "ValidPass#123")

    # Merchant cannot access admin endpoints
    assert client.get("/api/v1/admin/overview").status_code == 403
    assert client.get("/api/v1/admin/stores").status_code == 403

    # Merchant cannot query another store's data
    cross_store = client.get("/api/v1/analytics/dashboard?store_id=2")
    assert cross_store.status_code == 403
    assert cross_store.json()["error"]["code"] == "forbidden"

    # Merchant querying own store passes auth -> returns real dashboard KPIs
    own_store = client.get("/api/v1/analytics/dashboard")
    assert own_store.status_code == 200
    assert own_store.json()["store_id"] == 1
    assert own_store.json()["store_name"] == "Anker Direct"
    assert own_store.json()["total_reviews"] > 0

    # Admin can access admin endpoints and any store_id
    client.post("/api/v1/auth/logout")
    admin_login = _login(client, "platform_admin", "AdminPass#123")
    assert admin_login.status_code == 200
    assert admin_login.json()["redirect_to"] == "/admin/dashboard"
    overview = client.get("/api/v1/admin/overview")
    assert overview.status_code == 200
    assert overview.json()["monitored_stores"] == 25
    sony_dash = client.get("/api/v1/analytics/dashboard?store_id=2")
    assert sony_dash.status_code == 200
    assert sony_dash.json()["store_id"] == 2


def test_pydantic_input_validation_on_domain_endpoints(api_env):
    client, _ = api_env
    _login(client, "anker_merchant", "ValidPass#123")

    assert client.post("/api/v1/sentiment/analyze", json={"text": "   "}).status_code == 422
    assert client.post("/api/v1/recommendations/query", json={"query": "ice", "top_n": 99}).status_code == 422
    assert client.post("/api/v1/recommendations/query", json={"query": "ice", "min_rating": 6.0}).status_code == 422
    assert client.get("/api/v1/analytics/products?page=0").status_code == 422
    assert client.get("/api/v1/audit/sample?sentiment_filter=invalid").status_code == 422
    assert client.post("/api/v1/audit/batch", json={"reviews": []}).status_code == 422

    # Valid payloads return real 200 responses from migrated Phase 6 services
    sent = client.post("/api/v1/sentiment/analyze", json={"text": "Great battery life!"})
    assert sent.status_code == 200
    assert sent.json()["sentiment"] in ("positive", "negative", "neutral")

    rec = client.post("/api/v1/recommendations/query", json={"query": "ice maker", "top_n": 5})
    assert rec.status_code == 200
    assert len(rec.json()["recommendations"]) == 5

    sample = client.get("/api/v1/audit/sample")
    assert sample.status_code == 200
    assert sample.json()["summary"]["total_reviews"] == 25

    voc = client.get("/api/v1/analytics/voice-of-customer")
    assert voc.status_code == 200
    assert len(voc.json()["recent_negative_feedback"]) > 0

    products = client.get("/api/v1/analytics/products?page=1&page_size=5")
    assert products.status_code == 200
    assert len(products.json()["products"]) <= 5

    benchmarks = client.get("/api/v1/analytics/benchmarks")
    assert benchmarks.status_code == 200
    assert len(benchmarks.json()["price_tiers"]) == 4

    trends = client.get("/api/v1/analytics/trends?year_from=2018&year_to=2023")
    assert trends.status_code == 200
    assert len(trends.json()["yearly_trends"]) > 0


def test_openapi_exposes_all_v1_routes(api_env):
    client, _ = api_env
    paths = set(client.get("/openapi.json").json()["paths"].keys())
    expected = {
        "/health",
        "/api/v1/health",
        "/api/v1/health/ready",
        "/api/v1/auth/login",
        "/api/v1/auth/logout",
        "/api/v1/auth/me",
        "/api/v1/auth/change-password",
        "/api/v1/auth/sessions",
        "/api/v1/auth/sessions/{session_id}",
        "/api/v1/analytics/dashboard",
        "/api/v1/analytics/voice-of-customer",
        "/api/v1/analytics/products",
        "/api/v1/analytics/benchmarks",
        "/api/v1/analytics/trends",
        "/api/v1/admin/overview",
        "/api/v1/admin/stores",
        "/api/v1/sentiment/presets",
        "/api/v1/sentiment/analyze",
        "/api/v1/audit/sample",
        "/api/v1/audit/batch",
        "/api/v1/audit/upload",
        "/api/v1/audit/export",
        "/api/v1/recommendations/catalog",
        "/api/v1/recommendations/query",
    }
    assert expected.issubset(paths)
