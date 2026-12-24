"""
Web Portal Tests: Jinja2 Three-Role Portals, Legacy Redirects, Auth, RBAC & Static Assets.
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

ADMIN_PATHS = [
    "/admin/overview",
    "/admin/dashboard",
    "/admin/stores",
    "/admin/stores/compare",
    "/admin/stores/1",
    "/admin/analytics",
    "/admin/catalog",
    "/admin/trends",
    "/admin/settings",
]

MERCHANT_PATHS = [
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

CUSTOMER_PATHS = [
    "/customer/home",
    "/customer/explore",
    "/customer/analysis",
    "/customer/products/B01G8JO5F2",
    "/customer/products/B01G8JO5F2/alternatives",
    "/customer/recommendations",
    "/customer/profile",
    "/customer/settings",
]

LEGACY_MERCHANT_REDIRECTS = [
    ("/dashboard", "/merchant/dashboard"),
    ("/voice-of-customer", "/merchant/voice-of-customer"),
    ("/products", "/merchant/products"),
    ("/analytics", "/merchant/analytics"),
    ("/reviews/analyze", "/merchant/reviews/analyze"),
    ("/reviews/bulk-audit", "/merchant/reviews/bulk-audit"),
    ("/recommender", "/merchant/recommender"),
    ("/profile", "/merchant/profile"),
    ("/settings", "/merchant/settings"),
]


@pytest.fixture()
def web_client():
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
        seed.add(Store(store_id=1, store_name="Anker Direct"))
        seed.add_all([
            Account(
                username="merchant1",
                email="m1@ecie.test",
                full_name="Anker Manager",
                password_hash=hash_password("MerchantPass#123"),
                role="MERCHANT",
                store_id=1,
            ),
            Account(
                username="admin1",
                email="admin@ecie.test",
                full_name="Platform Admin",
                password_hash=hash_password("AdminPass#123"),
                role="ADMIN",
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
    )
    app = create_app(settings=settings)

    def _override_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client
    app.dependency_overrides.clear()
    engine.dispose()


def test_unauthenticated_pages_redirect_to_login(web_client: TestClient):
    for path in ["/"] + ADMIN_PATHS + MERCHANT_PATHS + CUSTOMER_PATHS + [src for src, _ in LEGACY_MERCHANT_REDIRECTS]:
        resp = web_client.get(path, follow_redirects=False)
        assert resp.status_code == 302, f"{path} should redirect unauthenticated users"
        assert resp.headers["location"].startswith("/login")


def test_login_page_and_open_redirect_protection(web_client: TestClient):
    resp = web_client.get("/login?next=//evil.example.com")
    assert resp.status_code == 200
    assert "E-CIE Platform" in resp.text
    assert "evil.example.com" not in resp.text

    css = web_client.get("/static/css/app.css")
    assert css.status_code == 200
    js = web_client.get("/static/js/app.js")
    assert js.status_code == 200
    logo = web_client.get("/static/img/logo.svg")
    assert logo.status_code == 200


def test_merchant_portal_pages_legacy_redirects_and_isolation(web_client: TestClient):
    assert web_client.post(
        "/api/v1/auth/login",
        json={"identifier": "merchant1", "password": "MerchantPass#123"},
    ).status_code == 200

    root = web_client.get("/", follow_redirects=False)
    assert root.status_code == 302
    assert root.headers["location"] == "/merchant/dashboard"

    for legacy_path, target_path in LEGACY_MERCHANT_REDIRECTS:
        redir = web_client.get(legacy_path, follow_redirects=False)
        assert redir.status_code == 302, f"{legacy_path} should redirect"
        assert redir.headers["location"] == target_path

    for path in MERCHANT_PATHS:
        resp = web_client.get(path)
        assert resp.status_code == 200, f"{path} failed to render"
        assert "Anker Direct" in resp.text
        assert "Merchant Portal" in resp.text
        assert "/admin/" not in resp.text
        assert "/customer/" not in resp.text

    for admin_path in ADMIN_PATHS:
        forbidden = web_client.get(admin_path)
        assert forbidden.status_code == 403, f"Merchant must get 403 on {admin_path}"
        assert "Administrator Access Required" in forbidden.text


def test_admin_portal_pages_render_without_merchant_ai_tools(web_client: TestClient):
    assert web_client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin1", "password": "AdminPass#123"},
    ).status_code == 200

    root = web_client.get("/", follow_redirects=False)
    assert root.status_code == 302
    assert root.headers["location"] == "/admin/dashboard"

    legacy = web_client.get("/admin/overview", follow_redirects=False)
    assert legacy.status_code == 302
    assert legacy.headers["location"] == "/admin/dashboard"

    forbidden_links = ["/reviews/analyze", "/reviews/bulk-audit", "/recommender", "/merchant/"]
    for path, expected_text in [
        ("/admin/dashboard", "Marketplace Intelligence Dashboard"),
        ("/admin/stores", "Store Directory"),
        ("/admin/stores/compare", "Compare Storefronts"),
        ("/admin/stores/1", "Storefront Analytics"),
        ("/admin/analytics", "Marketplace Analytics"),
        ("/admin/catalog", "Catalog Intelligence"),
        ("/admin/trends", "Trends &amp; Insights"),
        ("/admin/settings", "Administrator Account Settings"),
    ]:
        page = web_client.get(path)
        assert page.status_code == 200, f"{path} failed to render"
        assert expected_text in page.text
        assert "Platform Admin" in page.text
        for bad_link in forbidden_links:
            assert bad_link not in page.text, f"Admin page {path} must not expose {bad_link}"

    # Admin blocked from merchant HTML pages
    for m_path in MERCHANT_PATHS:
        resp = web_client.get(m_path)
        assert resp.status_code == 403, f"Admin must get 403 on {m_path}"
        assert "Merchant Access Required" in resp.text

    # Role-aware /settings & /profile redirect admin to /admin/settings
    assert web_client.get("/settings", follow_redirects=False).headers["location"] == "/admin/settings"
    assert web_client.get("/profile", follow_redirects=False).headers["location"] == "/admin/settings"


def test_customer_blocked_from_admin_and_merchant_html_pages(web_client: TestClient):
    reg = web_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Shopper Web",
            "username": "shopper_web",
            "email": "shopper_web@ecie.test",
            "password": "StrongPassword#1",
        },
    )
    assert reg.status_code == 201
    for path in ["/admin/dashboard", "/admin/stores", "/admin/analytics", "/admin/catalog", "/admin/trends", "/admin/settings"]:
        resp = web_client.get(path)
        assert resp.status_code == 403
        assert "Administrator Access Required" in resp.text

    for path in MERCHANT_PATHS:
        resp = web_client.get(path)
        assert resp.status_code == 403
        assert "Merchant Access Required" in resp.text


def test_customer_portal_pages_render_and_isolate_other_roles(web_client: TestClient):
    reg = web_client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Dana Shopper",
            "username": "dana_shopper",
            "email": "dana@ecie.test",
            "password": "StrongPassword#1",
        },
    )
    assert reg.status_code == 201
    assert reg.json()["redirect_to"] == "/customer/home"

    root = web_client.get("/", follow_redirects=False)
    assert root.status_code == 302
    assert root.headers["location"] == "/customer/home"

    assert web_client.get("/profile", follow_redirects=False).headers["location"] == "/customer/profile"
    assert web_client.get("/settings", follow_redirects=False).headers["location"] == "/customer/settings"

    for path, expected in [
        ("/customer/home", "Welcome, Dana Shopper"),
        ("/customer/explore", "Explore Products"),
        ("/customer/analysis", "Analyze a Product Before You Buy"),
        ("/customer/products/B01G8JO5F2", "Customer Sentiment Split"),
        ("/customer/products/B01G8JO5F2/alternatives", "Hero Alternative Recommendations"),
        ("/customer/recommendations?asin=B01G8JO5F2", "Side-by-Side Comparison"),
        ("/customer/profile", "My Profile"),
        ("/customer/settings", "Account Settings &amp; Security"),
    ]:
        page = web_client.get(path)
        assert page.status_code == 200, f"{path} failed to render"
        assert expected in page.text
        assert "E-CIE Shopper" in page.text
        assert "/admin/" not in page.text
        assert "/merchant/" not in page.text

    # Merchant and Admin blocked from Customer HTML pages
    for username, pwd in [("merchant1", "MerchantPass#123"), ("admin1", "AdminPass#123")]:
        web_client.post("/api/v1/auth/logout")
        assert web_client.post("/api/v1/auth/login", json={"identifier": username, "password": pwd}).status_code == 200
        for c_path in CUSTOMER_PATHS:
            resp = web_client.get(c_path)
            assert resp.status_code == 403, f"{username} must get 403 on {c_path}"
            assert "Customer Account Required" in resp.text
