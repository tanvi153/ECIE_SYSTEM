"""
Phase G Tests: Exhaustive 3x3 Role Access Matrix, Tampering Defenses,
Cross-Store Tenant Isolation, Cross-User Session Revocation & Portal Security.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.deps import get_db
from app.core.config import Settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import Account, Store
from app.main import create_app


ADMIN_API_GETS = [
    "/api/v1/admin/overview",
    "/api/v1/admin/dashboard",
    "/api/v1/admin/stores",
    "/api/v1/admin/stores/1",
    "/api/v1/admin/stores/compare?ids=1,2",
    "/api/v1/admin/analytics",
    "/api/v1/admin/catalog",
    "/api/v1/admin/trends",
]

MERCHANT_AI_API_GETS = [
    "/api/v1/sentiment/presets",
    "/api/v1/audit/sample",
    "/api/v1/recommendations/catalog",
]

ANALYTICS_API_GETS = [
    "/api/v1/analytics/dashboard",
    "/api/v1/analytics/voice-of-customer",
    "/api/v1/analytics/products",
    "/api/v1/analytics/benchmarks",
    "/api/v1/analytics/trends",
]

CUSTOMER_API_GETS = [
    "/api/v1/customer/home",
    "/api/v1/customer/categories",
    "/api/v1/customer/products",
    "/api/v1/customer/products/B01G8JO5F2",
    "/api/v1/customer/products/B01G8JO5F2/recommendations",
]

ADMIN_HTML_PAGES = [
    "/admin/dashboard",
    "/admin/stores",
    "/admin/stores/compare",
    "/admin/stores/1",
    "/admin/analytics",
    "/admin/catalog",
    "/admin/trends",
    "/admin/settings",
]

MERCHANT_HTML_PAGES = [
    "/merchant/dashboard",
    "/merchant/voice-of-customer",
    "/merchant/products",
    "/merchant/analytics",
    "/merchant/reviews/analyze",
    "/merchant/reviews/bulk-audit",
    "/merchant/recommender",
    "/merchant/profile",
    "/merchant/settings",
]

CUSTOMER_HTML_PAGES = [
    "/customer/home",
    "/customer/explore",
    "/customer/analysis",
    "/customer/products/B01G8JO5F2",
    "/customer/products/B01G8JO5F2/alternatives",
    "/customer/recommendations",
    "/customer/profile",
    "/customer/settings",
]


@pytest.fixture()
def matrix_app():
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
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with factory() as seed:
        seed.add_all([
            Store(store_id=1, store_name="Anker Direct"),
            Store(store_id=2, store_name="Sony Official"),
        ])
        seed.add_all([
            Account(
                username="admin_m",
                email="admin_m@ecie.test",
                full_name="Matrix Admin",
                password_hash=hash_password("AdminPass#123"),
                role="ADMIN",
                store_id=None,
            ),
            Account(
                username="merchant_1",
                email="m1_m@ecie.test",
                full_name="Merchant One",
                password_hash=hash_password("MerchantPass#123"),
                role="MERCHANT",
                store_id=1,
            ),
            Account(
                username="merchant_2",
                email="m2_m@ecie.test",
                full_name="Merchant Two",
                password_hash=hash_password("MerchantPass#123"),
                role="MERCHANT",
                store_id=2,
            ),
            Account(
                username="customer_m",
                email="cust_m@ecie.test",
                full_name="Matrix Customer",
                password_hash=hash_password("CustomerPass#123"),
                role="CUSTOMER",
                store_id=None,
            ),
        ])
        seed.commit()

    settings = Settings(
        app_env="testing",
        debug=False,
        analytics_data_mode="snapshot",
        database_url_override="sqlite:///:memory:",
        cookie_secure=False,
        rate_limit_enabled=False,
    )
    app = create_app(settings=settings)

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    yield app
    app.dependency_overrides.clear()
    engine.dispose()


def _login_bearer(client: TestClient, username: str, password: str) -> str:
    client.cookies.clear()
    resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": username, "password": password},
    )
    assert resp.status_code == 200, resp.text
    token = resp.cookies.get("ecie_session") or client.cookies.get("ecie_session")
    assert token, "Expected HttpOnly session cookie on login"
    client.cookies.clear()
    return token


def test_full_three_role_api_matrix(matrix_app):
    with TestClient(matrix_app) as client:
        # Anonymous -> 401 on all protected APIs
        for path in ADMIN_API_GETS + MERCHANT_AI_API_GETS + ANALYTICS_API_GETS + CUSTOMER_API_GETS:
            assert client.get(path).status_code == 401, f"Anon must get 401 on {path}"

        admin_tok = _login_bearer(client, "admin_m", "AdminPass#123")
        merch1_tok = _login_bearer(client, "merchant_1", "MerchantPass#123")
        cust_tok = _login_bearer(client, "customer_m", "CustomerPass#123")

        h_admin = {"Authorization": f"Bearer {admin_tok}"}
        h_merch1 = {"Authorization": f"Bearer {merch1_tok}"}
        h_cust = {"Authorization": f"Bearer {cust_tok}"}

        # ADMIN: allowed Admin + Analytics; forbidden Merchant AI + Customer
        for path in ADMIN_API_GETS + ANALYTICS_API_GETS:
            assert client.get(path, headers=h_admin).status_code == 200, f"ADMIN allowed {path}"
        for path in MERCHANT_AI_API_GETS + CUSTOMER_API_GETS:
            assert client.get(path, headers=h_admin).status_code == 403, f"ADMIN forbidden {path}"

        # MERCHANT: allowed Merchant AI + own Analytics; forbidden Admin + Customer
        for path in MERCHANT_AI_API_GETS + ANALYTICS_API_GETS:
            assert client.get(path, headers=h_merch1).status_code == 200, f"MERCHANT allowed {path}"
        for path in ADMIN_API_GETS + CUSTOMER_API_GETS:
            assert client.get(path, headers=h_merch1).status_code == 403, f"MERCHANT forbidden {path}"

        # CUSTOMER: allowed Customer; forbidden Admin + Merchant AI + Analytics
        for path in CUSTOMER_API_GETS:
            assert client.get(path, headers=h_cust).status_code == 200, f"CUSTOMER allowed {path}"
        for path in ADMIN_API_GETS + MERCHANT_AI_API_GETS + ANALYTICS_API_GETS:
            assert client.get(path, headers=h_cust).status_code == 403, f"CUSTOMER forbidden {path}"


def test_cross_store_tampering_and_merchant_ai_post_guards(matrix_app):
    with TestClient(matrix_app) as client:
        admin_tok = _login_bearer(client, "admin_m", "AdminPass#123")
        merch1_tok = _login_bearer(client, "merchant_1", "MerchantPass#123")
        cust_tok = _login_bearer(client, "customer_m", "CustomerPass#123")

        # Merchant 1 locked to store 1; tampering store_id=2 returns 403
        for path in [
            "/api/v1/analytics/dashboard?store_id=2",
            "/api/v1/analytics/voice-of-customer?store_id=2",
            "/api/v1/analytics/products?store_id=2",
            "/api/v1/analytics/benchmarks?store_id=2",
        ]:
            assert client.get(path, headers={"Authorization": f"Bearer {merch1_tok}"}).status_code == 403

        # Admin can inspect both store 1 and store 2
        assert client.get(
            "/api/v1/analytics/dashboard?store_id=2",
            headers={"Authorization": f"Bearer {admin_tok}"},
        ).status_code == 200

        # POST mutation guards on Merchant AI endpoints for ADMIN and CUSTOMER
        for role_tok in (admin_tok, cust_tok):
            hdr = {"Authorization": f"Bearer {role_tok}"}
            assert client.post(
                "/api/v1/sentiment/analyze",
                json={"text": "Great product!"},
                headers=hdr,
            ).status_code == 403
            assert client.post(
                "/api/v1/audit/batch",
                json={"reviews": ["Good"]},
                headers=hdr,
            ).status_code == 403
            assert client.post(
                "/api/v1/audit/export",
                json={"reviews": ["Good"]},
                headers=hdr,
            ).status_code == 403
            assert client.post(
                "/api/v1/recommendations/query",
                json={"mode": "text", "query": "headphones", "top_n": 3},
                headers=hdr,
            ).status_code == 403


def test_cross_user_session_revocation_and_revoked_token_rejected(matrix_app):
    with TestClient(matrix_app) as client:
        merch1_tok = _login_bearer(client, "merchant_1", "MerchantPass#123")
        cust_tok = _login_bearer(client, "customer_m", "CustomerPass#123")

        # Fetch merchant 1's session ID
        m_sessions = client.get(
            "/api/v1/auth/sessions",
            headers={"Authorization": f"Bearer {merch1_tok}"},
        ).json()
        assert len(m_sessions) >= 1
        m_session_id = m_sessions[0]["id"]

        # Customer tries to revoke Merchant 1's session -> 404 (scoped to owner)
        cross_del = client.delete(
            f"/api/v1/auth/sessions/{m_session_id}",
            headers={"Authorization": f"Bearer {cust_tok}"},
        )
        assert cross_del.status_code == 404

        # Merchant 1 session still works
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {merch1_tok}"},
        ).status_code == 200

        # Logout revokes Bearer session immediately
        assert client.post(
            "/api/v1/auth/logout",
            headers={"Authorization": f"Bearer {merch1_tok}"},
        ).status_code == 200
        assert client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {merch1_tok}"},
        ).status_code == 401


def test_full_three_role_html_matrix(matrix_app):
    with TestClient(matrix_app) as client:
        # Unauthenticated redirects to /login on every portal page
        for path in ADMIN_HTML_PAGES + MERCHANT_HTML_PAGES + CUSTOMER_HTML_PAGES:
            resp = client.get(path, follow_redirects=False)
            assert resp.status_code == 302
            assert resp.headers["location"].startswith("/login")

        role_specs = [
            ("admin_m", "AdminPass#123", ADMIN_HTML_PAGES, MERCHANT_HTML_PAGES + CUSTOMER_HTML_PAGES),
            ("merchant_1", "MerchantPass#123", MERCHANT_HTML_PAGES, ADMIN_HTML_PAGES + CUSTOMER_HTML_PAGES),
            ("customer_m", "CustomerPass#123", CUSTOMER_HTML_PAGES, ADMIN_HTML_PAGES + MERCHANT_HTML_PAGES),
        ]
        for username, pwd, allowed, forbidden in role_specs:
            client.post("/api/v1/auth/logout")
            assert client.post("/api/v1/auth/login", json={"identifier": username, "password": pwd}).status_code == 200
            for path in allowed:
                assert client.get(path).status_code == 200, f"{username} allowed HTML {path}"
            for path in forbidden:
                assert client.get(path).status_code == 403, f"{username} forbidden HTML {path}"
