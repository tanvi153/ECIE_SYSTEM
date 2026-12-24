"""
Jinja2 Server-Side Rendered Page Routes for the Unified E-CIE Three-Role Platform.

Every protected page redirects unauthenticated browsers to `/login?next=<path>`
and enforces strict role-based access control independently on the backend:
    - ADMIN:    `/admin/*` (no merchant AI tools)
    - MERCHANT: `/merchant/*` (assigned storefront scope)
    - CUSTOMER: `/customer/*` (consumer product discovery & review analysis)
"""

from pathlib import Path
from typing import Optional
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.api.v1.deps import get_app_settings, get_db
from app.core.config import Settings
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.roles import UserRole, home_path_for_role, normalize_role
from app.db.models import Account
from app.services.auth_service import resolve_session

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

router = APIRouter(include_in_schema=False)


def safe_next_path(raw_next: Optional[str]) -> str:
    """Allows only safe same-origin relative redirect paths (blocks open redirects)."""
    if not raw_next:
        return ""
    candidate = raw_next.strip()
    if candidate.startswith("/") and not candidate.startswith("//") and "\\" not in candidate:
        return candidate
    return ""


def _resolve_web_user(
    request: Request,
    db: Session,
    settings: Settings,
) -> Optional[Account]:
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        return None
    try:
        account, _ = resolve_session(db, raw_token=raw_token)
        return account
    except (UnauthorizedError, ForbiddenError):
        return None


def _forbidden_page(request: Request, *, title: str, message: str):
    return templates.TemplateResponse(
        request=request,
        name="pages/error.html",
        context={
            "status_code": 403,
            "error_title": title,
            "error_message": message,
        },
        status_code=403,
    )


def _render_protected(
    request: Request,
    *,
    template_name: str,
    active_page: str,
    page_title: str,
    db: Session,
    settings: Settings,
    allowed_roles: tuple[str, ...],
    forbidden_title: str,
    forbidden_message: str,
    extra_context: Optional[dict] = None,
):
    user = _resolve_web_user(request, db, settings)
    if user is None:
        next_target = quote(request.url.path, safe="/")
        return RedirectResponse(url=f"/login?next={next_target}", status_code=302)

    if normalize_role(user.role) not in allowed_roles:
        return _forbidden_page(request, title=forbidden_title, message=forbidden_message)

    context = {
        "current_user": user,
        "active_page": active_page,
        "page_title": page_title,
    }
    if extra_context:
        context.update(extra_context)

    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context=context,
    )


def _render_admin(
    request: Request,
    *,
    template_name: str,
    active_page: str,
    page_title: str,
    db: Session,
    settings: Settings,
    extra_context: Optional[dict] = None,
):
    return _render_protected(
        request,
        template_name=template_name,
        active_page=active_page,
        page_title=page_title,
        db=db,
        settings=settings,
        allowed_roles=(UserRole.ADMIN.value,),
        forbidden_title="Administrator Access Required",
        forbidden_message="Your account does not have permission to access the Platform Administrator portal.",
        extra_context=extra_context,
    )


def _render_merchant(
    request: Request,
    *,
    template_name: str,
    active_page: str,
    page_title: str,
    db: Session,
    settings: Settings,
    extra_context: Optional[dict] = None,
):
    return _render_protected(
        request,
        template_name=template_name,
        active_page=active_page,
        page_title=page_title,
        db=db,
        settings=settings,
        allowed_roles=(UserRole.MERCHANT.value,),
        forbidden_title="Merchant Access Required",
        forbidden_message="Your account does not have permission to access the Merchant Portal.",
        extra_context=extra_context,
    )


def _render_customer(
    request: Request,
    *,
    template_name: str,
    active_page: str,
    page_title: str,
    db: Session,
    settings: Settings,
    extra_context: Optional[dict] = None,
):
    return _render_protected(
        request,
        template_name=template_name,
        active_page=active_page,
        page_title=page_title,
        db=db,
        settings=settings,
        allowed_roles=(UserRole.CUSTOMER.value,),
        forbidden_title="Customer Account Required",
        forbidden_message="This consumer product discovery view is scoped to individual customer accounts.",
        extra_context=extra_context,
    )


def _redirect_for_role(
    request: Request,
    *,
    db: Session,
    settings: Settings,
    role_targets: dict[str, str],
    forbidden_title: str,
    forbidden_message: str,
):
    user = _resolve_web_user(request, db, settings)
    if user is None:
        next_target = quote(request.url.path, safe="/")
        return RedirectResponse(url=f"/login?next={next_target}", status_code=302)
    target = role_targets.get(normalize_role(user.role))
    if not target:
        return _forbidden_page(request, title=forbidden_title, message=forbidden_message)
    return RedirectResponse(url=target, status_code=302)


# ---------------------------------------------------------------------------
# Public Entry & Authentication Pages
# ---------------------------------------------------------------------------
@router.get("/")
def root_redirect(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    user = _resolve_web_user(request, db, settings)
    if user is None:
        return RedirectResponse(url="/login", status_code=302)
    return RedirectResponse(url=home_path_for_role(user.role), status_code=302)


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    next: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    user = _resolve_web_user(request, db, settings)
    if user is not None:
        return RedirectResponse(url=home_path_for_role(user.role), status_code=302)
    return templates.TemplateResponse(
        request=request,
        name="pages/login.html",
        context={"next_url": safe_next_path(next)},
    )


@router.get("/register", response_class=HTMLResponse)
def register_page(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    user = _resolve_web_user(request, db, settings)
    if user is not None:
        return RedirectResponse(url=home_path_for_role(user.role), status_code=302)
    return templates.TemplateResponse(
        request=request,
        name="pages/register.html",
        context={},
    )


# ---------------------------------------------------------------------------
# Platform Administrator Portal (`/admin/*`) — ADMIN only
# ---------------------------------------------------------------------------
@router.get("/admin/overview")
def admin_overview_redirect(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _redirect_for_role(
        request,
        db=db,
        settings=settings,
        role_targets={UserRole.ADMIN.value: "/admin/dashboard"},
        forbidden_title="Administrator Access Required",
        forbidden_message="Your account does not have permission to access the Platform Administrator portal.",
    )


@router.get("/admin/dashboard", response_class=HTMLResponse)
def admin_dashboard_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_admin(
        request,
        template_name="pages/admin_dashboard.html",
        active_page="admin_dashboard",
        page_title="Admin Dashboard",
        db=db,
        settings=settings,
    )


@router.get("/admin/stores", response_class=HTMLResponse)
def admin_stores_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_admin(
        request,
        template_name="pages/admin_stores.html",
        active_page="admin_stores",
        page_title="Store Directory",
        db=db,
        settings=settings,
    )


@router.get("/admin/stores/compare", response_class=HTMLResponse)
def admin_stores_compare_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_admin(
        request,
        template_name="pages/admin_store_compare.html",
        active_page="admin_stores",
        page_title="Compare Storefronts",
        db=db,
        settings=settings,
    )


@router.get("/admin/stores/{store_id}", response_class=HTMLResponse)
def admin_store_detail_page(
    store_id: int,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    return _render_admin(
        request,
        template_name="pages/admin_store_detail.html",
        active_page="admin_stores",
        page_title="Storefront Analytics",
        db=db,
        settings=settings,
        extra_context={"store_id": store_id},
    )


@router.get("/admin/analytics", response_class=HTMLResponse)
def admin_analytics_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_admin(
        request,
        template_name="pages/admin_analytics.html",
        active_page="admin_analytics",
        page_title="Marketplace Analytics",
        db=db,
        settings=settings,
    )


@router.get("/admin/catalog", response_class=HTMLResponse)
def admin_catalog_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_admin(
        request,
        template_name="pages/admin_catalog.html",
        active_page="admin_catalog",
        page_title="Catalog Intelligence",
        db=db,
        settings=settings,
    )


@router.get("/admin/trends", response_class=HTMLResponse)
def admin_trends_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_admin(
        request,
        template_name="pages/admin_trends.html",
        active_page="admin_trends",
        page_title="Trends & Insights",
        db=db,
        settings=settings,
    )


@router.get("/admin/settings", response_class=HTMLResponse)
def admin_settings_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_admin(
        request,
        template_name="pages/admin_settings.html",
        active_page="admin_settings",
        page_title="Account Settings",
        db=db,
        settings=settings,
    )


# ---------------------------------------------------------------------------
# Merchant Portal (`/merchant/*`) — MERCHANT only
# ---------------------------------------------------------------------------
@router.get("/merchant/dashboard", response_class=HTMLResponse)
def merchant_dashboard_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/dashboard.html",
        active_page="dashboard",
        page_title="Merchant Dashboard",
        db=db,
        settings=settings,
    )


@router.get("/merchant/voice-of-customer", response_class=HTMLResponse)
def merchant_voc_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/voice_of_customer.html",
        active_page="voice_of_customer",
        page_title="Voice of Customer",
        db=db,
        settings=settings,
    )


@router.get("/merchant/products", response_class=HTMLResponse)
def merchant_products_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/products.html",
        active_page="products",
        page_title="My Product Catalog",
        db=db,
        settings=settings,
    )


@router.get("/merchant/analytics", response_class=HTMLResponse)
def merchant_analytics_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/analytics.html",
        active_page="analytics",
        page_title="Product Analytics",
        db=db,
        settings=settings,
    )


@router.get("/merchant/reviews/analyze", response_class=HTMLResponse)
def merchant_review_analyzer_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/review_analyzer.html",
        active_page="review_analyzer",
        page_title="Review Analyzer (XAI)",
        db=db,
        settings=settings,
    )


@router.get("/merchant/reviews/bulk-audit", response_class=HTMLResponse)
def merchant_bulk_audit_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/bulk_audit.html",
        active_page="bulk_audit",
        page_title="Bulk Review Auditor",
        db=db,
        settings=settings,
    )


@router.get("/merchant/recommender", response_class=HTMLResponse)
def merchant_recommender_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/recommender.html",
        active_page="recommender",
        page_title="Product Recommender",
        db=db,
        settings=settings,
    )


@router.get("/merchant/profile", response_class=HTMLResponse)
def merchant_profile_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/profile.html",
        active_page="profile",
        page_title="Merchant Profile",
        db=db,
        settings=settings,
    )


@router.get("/merchant/settings", response_class=HTMLResponse)
def merchant_settings_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_merchant(
        request,
        template_name="pages/settings.html",
        active_page="settings",
        page_title="Settings",
        db=db,
        settings=settings,
    )


# ---------------------------------------------------------------------------
# Individual Customer Portal (`/customer/*`) — CUSTOMER only
# ---------------------------------------------------------------------------
@router.get("/customer/home", response_class=HTMLResponse)
def customer_home_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_customer(
        request,
        template_name="pages/customer_home.html",
        active_page="customer_home",
        page_title="Discover Products",
        db=db,
        settings=settings,
    )


@router.get("/customer/explore", response_class=HTMLResponse)
def customer_explore_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_customer(
        request,
        template_name="pages/customer_explore.html",
        active_page="customer_explore",
        page_title="Explore Products",
        db=db,
        settings=settings,
    )


@router.get("/customer/analysis", response_class=HTMLResponse)
def customer_analysis_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_customer(
        request,
        template_name="pages/customer_analysis_search.html",
        active_page="customer_analysis",
        page_title="Product Analysis",
        db=db,
        settings=settings,
    )


@router.get("/customer/products/{parent_asin}/alternatives", response_class=HTMLResponse)
def customer_product_alternatives_page(
    parent_asin: str,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    return _render_customer(
        request,
        template_name="pages/customer_recommendations.html",
        active_page="customer_recommendations",
        page_title="Hero Recommendations",
        db=db,
        settings=settings,
        extra_context={"initial_asin": parent_asin},
    )


@router.get("/customer/products/{parent_asin}", response_class=HTMLResponse)
def customer_product_detail_page(
    parent_asin: str,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    return _render_customer(
        request,
        template_name="pages/customer_product_detail.html",
        active_page="customer_analysis",
        page_title="Product Review Analysis",
        db=db,
        settings=settings,
        extra_context={"parent_asin": parent_asin},
    )


@router.get("/customer/recommendations", response_class=HTMLResponse)
def customer_recommendations_page(
    request: Request,
    asin: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    return _render_customer(
        request,
        template_name="pages/customer_recommendations.html",
        active_page="customer_recommendations",
        page_title="Hero Recommendations",
        db=db,
        settings=settings,
        extra_context={"initial_asin": asin or ""},
    )


@router.get("/customer/profile", response_class=HTMLResponse)
def customer_profile_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_customer(
        request,
        template_name="pages/customer_profile.html",
        active_page="customer_profile",
        page_title="My Profile",
        db=db,
        settings=settings,
    )


@router.get("/customer/settings", response_class=HTMLResponse)
def customer_settings_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_customer(
        request,
        template_name="pages/customer_settings.html",
        active_page="customer_settings",
        page_title="Settings",
        db=db,
        settings=settings,
    )


# ---------------------------------------------------------------------------
# Legacy URL Redirects (Preserves Bookmarks with Strict RBAC)
# ---------------------------------------------------------------------------
def _legacy_merchant_redirect(path_target: str):
    def _handler(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
        return _redirect_for_role(
            request,
            db=db,
            settings=settings,
            role_targets={UserRole.MERCHANT.value: path_target},
            forbidden_title="Merchant Access Required",
            forbidden_message="Your account does not have permission to access the Merchant Portal.",
        )

    return _handler


router.add_api_route("/dashboard", _legacy_merchant_redirect("/merchant/dashboard"), methods=["GET"])
router.add_api_route("/voice-of-customer", _legacy_merchant_redirect("/merchant/voice-of-customer"), methods=["GET"])
router.add_api_route("/products", _legacy_merchant_redirect("/merchant/products"), methods=["GET"])
router.add_api_route("/analytics", _legacy_merchant_redirect("/merchant/analytics"), methods=["GET"])
router.add_api_route("/reviews/analyze", _legacy_merchant_redirect("/merchant/reviews/analyze"), methods=["GET"])
router.add_api_route("/reviews/bulk-audit", _legacy_merchant_redirect("/merchant/reviews/bulk-audit"), methods=["GET"])
router.add_api_route("/recommender", _legacy_merchant_redirect("/merchant/recommender"), methods=["GET"])


@router.get("/profile")
def legacy_profile_redirect(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _redirect_for_role(
        request,
        db=db,
        settings=settings,
        role_targets={
            UserRole.ADMIN.value: "/admin/settings",
            UserRole.MERCHANT.value: "/merchant/profile",
            UserRole.CUSTOMER.value: "/customer/profile",
        },
        forbidden_title="Access Denied",
        forbidden_message="Your role cannot access this profile page.",
    )


@router.get("/settings")
def legacy_settings_redirect(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _redirect_for_role(
        request,
        db=db,
        settings=settings,
        role_targets={
            UserRole.ADMIN.value: "/admin/settings",
            UserRole.MERCHANT.value: "/merchant/settings",
            UserRole.CUSTOMER.value: "/customer/settings",
        },
        forbidden_title="Access Denied",
        forbidden_message="Your role cannot access this settings page.",
    )
