"""
Phase 7 Tests: Jinja2 Merchant SaaS Pages, Auth Redirects, RBAC & Static Assets.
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
from app.db.models import MerchantAccount, Store
from app.main import create_app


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
            MerchantAccount(
                username="merchant1",
                email="m1@ecie.test",
                full_name="Anker Manager",
                password_hash=hash_password("MerchantPass#123"),
                role="merchant",
                store_id=1,
            ),
            MerchantAccount(
                username="admin1",
                email="admin@ecie.test",
                full_name="Platform Admin",
                password_hash=hash_password("AdminPass#123"),
                role="admin",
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
    for path in [
        "/",
        "/dashboard",
        "/voice-of-customer",
        "/products",
        "/analytics",
        "/admin/overview",
        "/reviews/analyze",
        "/reviews/bulk-audit",
        "/recommender",
        "/profile",
        "/settings",
    ]:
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


def test_merchant_pages_render_and_hide_admin_link(web_client: TestClient):
    assert web_client.post(
        "/api/v1/auth/login",
        json={"identifier": "merchant1", "password": "MerchantPass#123"},
    ).status_code == 200

    for path in [
        "/dashboard",
        "/voice-of-customer",
        "/products",
        "/analytics",
        "/reviews/analyze",
        "/reviews/bulk-audit",
        "/recommender",
        "/profile",
        "/settings",
    ]:
        resp = web_client.get(path)
        assert resp.status_code == 200, f"{path} failed to render"
        assert "Anker Direct" in resp.text
        assert "/admin/overview" not in resp.text

    # Merchant blocked from admin HTML page with styled 403
    forbidden = web_client.get("/admin/overview")
    assert forbidden.status_code == 403
    assert "Administrator Access Required" in forbidden.text


def test_admin_can_view_marketplace_overview_page(web_client: TestClient):
    assert web_client.post(
        "/api/v1/auth/login",
        json={"identifier": "admin1", "password": "AdminPass#123"},
    ).status_code == 200

    root = web_client.get("/", follow_redirects=False)
    assert root.status_code == 302
    assert root.headers["location"] == "/admin/overview"

    page = web_client.get("/admin/overview")
    assert page.status_code == 200
    assert "Global Marketplace Overview" in page.text
    assert "/admin/overview" in page.text
