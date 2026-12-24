"""
Phase C Tests: Three-Role Admin & Customer REST APIs, Store Comparison,
Catalog Intelligence, Product Discovery, Live Review Analysis, Hero Alternatives,
and Strict Three-Role RBAC Isolation.
"""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1.deps import get_db
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.base import Base
from app.db.models import Account, Store
from app.main import create_app
from app.services import customer_service
from app.services.ml_registry import MLRegistry


def _build_client():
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
                username="admin_c",
                email="admin_c@ecie.test",
                full_name="Admin C",
                password_hash=hash_password("AdminPass#123"),
                role="ADMIN",
                store_id=None,
            ),
            Account(
                username="merchant_c",
                email="merchant_c@ecie.test",
                full_name="Merchant C",
                password_hash=hash_password("MerchantPass#123"),
                role="MERCHANT",
                store_id=1,
            ),
            Account(
                username="customer_c",
                email="customer_c@ecie.test",
                full_name="Customer C",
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
    return app, engine


def _login(client: TestClient, username: str, password: str) -> None:
    client.post("/api/v1/auth/logout")
    resp = client.post(
        "/api/v1/auth/login",
        json={"identifier": username, "password": password},
    )
    assert resp.status_code == 200, resp.text


def test_admin_marketplace_apis():
    app, engine = _build_client()
    try:
        with TestClient(app) as client:
            _login(client, "admin_c", "AdminPass#123")

            dash = client.get("/api/v1/admin/dashboard")
            assert dash.status_code == 200
            d = dash.json()
            assert d["total_monitored_stores"] == 25
            assert d["total_monitored_products"] > 0
            assert d["total_reviews"] > 0
            assert len(d["brand_performance"]) == 25
            assert len(d["top_brands"]) == 5
            assert len(d["underperforming_brands"]) == 5
            assert len(d["category_ratings"]) > 0
            assert len(d["yearly_trends"]) > 0

            stores = client.get("/api/v1/admin/stores")
            assert stores.status_code == 200
            store_list = stores.json()
            assert len(store_list) == 25
            sid1 = store_list[0]["store_id"]
            sid2 = store_list[1]["store_id"]

            detail = client.get(f"/api/v1/admin/stores/{sid1}")
            assert detail.status_code == 200
            detail_body = detail.json()
            assert detail_body["kpis"]["store_id"] == sid1
            assert detail_body["total_products"] > 0
            assert "benchmarks" in detail_body

            assert client.get("/api/v1/admin/stores/999999").status_code == 404

            # Compare happy path (route ordering check: /stores/compare before /stores/{id})
            cmp_ok = client.get(f"/api/v1/admin/stores/compare?ids={sid1},{sid2}")
            assert cmp_ok.status_code == 200
            cmp_body = cmp_ok.json()
            assert len(cmp_body["stores"]) == 2
            assert len(cmp_body["price_tier_breakdown"]) == 2

            # Validation errors & missing store
            assert client.get(f"/api/v1/admin/stores/compare?ids={sid1}").status_code == 422
            assert client.get("/api/v1/admin/stores/compare?ids=abc,def").status_code == 422
            assert client.get(f"/api/v1/admin/stores/compare?ids={sid1},999999").status_code == 404

            analytics = client.get("/api/v1/admin/analytics")
            assert analytics.status_code == 200
            assert analytics.json()["total_monitored_stores"] == 25

            catalog = client.get("/api/v1/admin/catalog")
            assert catalog.status_code == 200
            cat_body = catalog.json()
            assert (
                cat_body["hero_count"] + cat_body["standard_count"] + cat_body["at_risk_count"]
                == cat_body["total_products"]
            )
            assert len(cat_body["categories"]) > 0
            assert len(cat_body["top_hero_products"]) > 0

            trends = client.get("/api/v1/admin/trends?year_from=2018&year_to=2022")
            assert trends.status_code == 200
            assert len(trends.json()["yearly_trends"]) > 0
    finally:
        engine.dispose()


def test_customer_discovery_analysis_and_hero_recommendations():
    app, engine = _build_client()
    try:
        with TestClient(app) as client:
            _login(client, "customer_c", "CustomerPass#123")

            home = client.get("/api/v1/customer/home")
            assert home.status_code == 200
            hb = home.json()
            assert hb["catalog_size"] > 1000
            assert len(hb["categories"]) > 0
            assert len(hb["top_rated_products"]) > 0
            assert len(hb["hero_products"]) > 0

            cats = client.get("/api/v1/customer/categories")
            assert cats.status_code == 200
            first_cat = cats.json()[0]["category"]

            explore = client.get(
                "/api/v1/customer/products",
                params={
                    "category": first_cat,
                    "min_rating": 3.5,
                    "min_price": 10,
                    "max_price": 200,
                    "sort": "top_rated",
                    "page": 1,
                    "page_size": 12,
                },
            )
            assert explore.status_code == 200
            eb = explore.json()
            assert eb["pagination"]["page_size"] == 12
            assert len(eb["items"]) > 0
            for item in eb["items"]:
                assert item["category"] == first_cat
                assert item["avg_rating"] >= 3.5
                assert 10 <= item["price"] <= 200

            target_asin = eb["items"][0]["parent_asin"]

            # Offline SQLite DB has no `reviews` table -> gracefully falls back to snapshot
            analysis = client.get(f"/api/v1/customer/products/{target_asin}")
            assert analysis.status_code == 200
            ab = analysis.json()
            assert ab["product"]["parent_asin"] == target_asin
            assert ab["reviews_source"] == "snapshot"
            assert ab["positive_reviews"] + ab["negative_reviews"] + ab["neutral_reviews"] == ab["product"]["total_reviews"]
            assert "disclaimer" in ab

            assert client.get("/api/v1/customer/products/NONEXISTENTASIN").status_code == 404

            recs = client.get(f"/api/v1/customer/products/{target_asin}/recommendations?top_n=4")
            assert recs.status_code == 200
            rb = recs.json()
            assert rb["target_product"]["parent_asin"] == target_asin
            assert 1 <= len(rb["alternatives"]) <= 4
            scores = [alt["hero_score"] for alt in rb["alternatives"]]
            assert scores == sorted(scores, reverse=True)
            for alt in rb["alternatives"]:
                assert alt["product"]["parent_asin"] != target_asin
                assert alt["product"]["category"] == first_cat
                assert len(alt["why_recommended"]) >= 1
                assert "rating_delta" in alt
                assert "sentiment_delta_pct" in alt

            assert client.get("/api/v1/customer/products/NONEXISTENTASIN/recommendations").status_code == 404
    finally:
        engine.dispose()


def test_customer_live_postgres_review_analysis():
    settings = get_settings()
    pg_engine = create_engine(settings.database_url)
    pg_factory = sessionmaker(bind=pg_engine)
    registry = MLRegistry(settings)
    try:
        with pg_factory() as db:
            result = customer_service.analyze_product(
                registry.get_price_vs_rating_df(),
                parent_asin="B01G8JO5F2",
                db=db,
                sample_limit=5,
            )
            assert result["reviews_source"] == "database"
            assert result["product"]["total_reviews"] > 1000
            assert result["positive_reviews"] + result["negative_reviews"] + result["neutral_reviews"] == result["product"]["total_reviews"]
            assert len(result["positive_reviews_sample"]) == 5
            assert len(result["negative_reviews_sample"]) == 5
            assert len(result["appreciated_themes"]) > 0
            assert len(result["complaint_themes"]) > 0
            assert result["product"]["title_is_placeholder"] is True
            assert len(result["inferred_topics"]) > 0
    finally:
        pg_engine.dispose()


def test_strict_three_role_api_isolation():
    app, engine = _build_client()
    admin_paths = [
        "/api/v1/admin/overview",
        "/api/v1/admin/dashboard",
        "/api/v1/admin/stores",
        "/api/v1/admin/stores/1",
        "/api/v1/admin/stores/compare?ids=1,2",
        "/api/v1/admin/analytics",
        "/api/v1/admin/catalog",
        "/api/v1/admin/trends",
    ]
    customer_paths = [
        "/api/v1/customer/home",
        "/api/v1/customer/categories",
        "/api/v1/customer/products",
        "/api/v1/customer/products/B01G8JO5F2",
        "/api/v1/customer/products/B01G8JO5F2/recommendations",
    ]
    try:
        with TestClient(app) as client:
            # Unauthenticated -> 401
            for path in admin_paths + customer_paths:
                assert client.get(path).status_code == 401, f"Anon must get 401 on {path}"

            # CUSTOMER blocked from all ADMIN routes
            _login(client, "customer_c", "CustomerPass#123")
            for path in admin_paths:
                assert client.get(path).status_code == 403, f"CUSTOMER must get 403 on {path}"

            # MERCHANT blocked from all ADMIN and CUSTOMER routes
            _login(client, "merchant_c", "MerchantPass#123")
            for path in admin_paths + customer_paths:
                assert client.get(path).status_code == 403, f"MERCHANT must get 403 on {path}"

            # ADMIN blocked from all CUSTOMER routes
            _login(client, "admin_c", "AdminPass#123")
            for path in customer_paths:
                assert client.get(path).status_code == 403, f"ADMIN must get 403 on {path}"
    finally:
        engine.dispose()
