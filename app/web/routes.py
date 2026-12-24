"""
Jinja2 Server-Side Rendered Page Routes for the E-CIE Merchant SaaS Dashboard.

Every protected page redirects unauthenticated browsers to `/login?next=<path>`
and enforces role-based access control (`ADMIN` only for `/admin/*`).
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


def _render_protected(
    request: Request,
    *,
    template_name: str,
    active_page: str,
    page_title: str,
    db: Session,
    settings: Settings,
    admin_only: bool = False,
    extra_context: Optional[dict] = None,
):
    user = _resolve_web_user(request, db, settings)
    if user is None:
        next_target = quote(request.url.path, safe="/")
        return RedirectResponse(url=f"/login?next={next_target}", status_code=302)

    if admin_only and normalize_role(user.role) != UserRole.ADMIN.value:
        return templates.TemplateResponse(
            request=request,
            name="pages/error.html",
            context={
                "status_code": 403,
                "error_title": "Administrator Access Required",
                "error_message": "Your account does not have permission to access the Platform Administrator portal.",
            },
            status_code=403,
        )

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


@router.get("/")
def root_redirect(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    user = _resolve_web_user(request, db, settings)
    if user is None:
        return RedirectResponse(url="/login", status_code=302)
    target = home_path_for_role(user.role)
    return RedirectResponse(url=target, status_code=302)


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


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/dashboard.html",
        active_page="dashboard",
        page_title="Dashboard",
        db=db,
        settings=settings,
    )


@router.get("/voice-of-customer", response_class=HTMLResponse)
def voc_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/voice_of_customer.html",
        active_page="voice_of_customer",
        page_title="Voice of Customer",
        db=db,
        settings=settings,
    )


@router.get("/products", response_class=HTMLResponse)
def products_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/products.html",
        active_page="products",
        page_title="Product Matrix",
        db=db,
        settings=settings,
    )


@router.get("/analytics", response_class=HTMLResponse)
def analytics_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/analytics.html",
        active_page="analytics",
        page_title="Analytics & Trends",
        db=db,
        settings=settings,
    )


@router.get("/admin/overview")
def admin_overview_redirect(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    user = _resolve_web_user(request, db, settings)
    if user is None:
        next_target = quote(request.url.path, safe="/")
        return RedirectResponse(url=f"/login?next={next_target}", status_code=302)
    if normalize_role(user.role) != UserRole.ADMIN.value:
        return templates.TemplateResponse(
            request=request,
            name="pages/error.html",
            context={
                "status_code": 403,
                "error_title": "Administrator Access Required",
                "error_message": "Your account does not have permission to access the Platform Administrator portal.",
            },
            status_code=403,
        )
    return RedirectResponse(url="/admin/dashboard", status_code=302)


@router.get("/admin/dashboard", response_class=HTMLResponse)
def admin_dashboard_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/admin_dashboard.html",
        active_page="admin_dashboard",
        page_title="Admin Dashboard",
        db=db,
        settings=settings,
        admin_only=True,
    )


@router.get("/admin/stores", response_class=HTMLResponse)
def admin_stores_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/admin_stores.html",
        active_page="admin_stores",
        page_title="Store Directory",
        db=db,
        settings=settings,
        admin_only=True,
    )


@router.get("/admin/stores/compare", response_class=HTMLResponse)
def admin_stores_compare_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/admin_store_compare.html",
        active_page="admin_stores",
        page_title="Compare Storefronts",
        db=db,
        settings=settings,
        admin_only=True,
    )


@router.get("/admin/stores/{store_id}", response_class=HTMLResponse)
def admin_store_detail_page(
    store_id: int,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
):
    return _render_protected(
        request,
        template_name="pages/admin_store_detail.html",
        active_page="admin_stores",
        page_title="Storefront Analytics",
        db=db,
        settings=settings,
        admin_only=True,
        extra_context={"store_id": store_id},
    )


@router.get("/admin/analytics", response_class=HTMLResponse)
def admin_analytics_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/admin_analytics.html",
        active_page="admin_analytics",
        page_title="Marketplace Analytics",
        db=db,
        settings=settings,
        admin_only=True,
    )


@router.get("/admin/catalog", response_class=HTMLResponse)
def admin_catalog_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/admin_catalog.html",
        active_page="admin_catalog",
        page_title="Catalog Intelligence",
        db=db,
        settings=settings,
        admin_only=True,
    )


@router.get("/admin/trends", response_class=HTMLResponse)
def admin_trends_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/admin_trends.html",
        active_page="admin_trends",
        page_title="Trends & Insights",
        db=db,
        settings=settings,
        admin_only=True,
    )


@router.get("/admin/settings", response_class=HTMLResponse)
def admin_settings_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/admin_settings.html",
        active_page="admin_settings",
        page_title="Account Settings",
        db=db,
        settings=settings,
        admin_only=True,
    )


@router.get("/reviews/analyze", response_class=HTMLResponse)
def review_analyzer_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/review_analyzer.html",
        active_page="review_analyzer",
        page_title="Review Analyzer (XAI)",
        db=db,
        settings=settings,
    )


@router.get("/reviews/bulk-audit", response_class=HTMLResponse)
def bulk_audit_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/bulk_audit.html",
        active_page="bulk_audit",
        page_title="Bulk Review Auditor",
        db=db,
        settings=settings,
    )


@router.get("/recommender", response_class=HTMLResponse)
def recommender_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/recommender.html",
        active_page="recommender",
        page_title="Smart Product Recommender",
        db=db,
        settings=settings,
    )


@router.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/profile.html",
        active_page="profile",
        page_title="Merchant Profile",
        db=db,
        settings=settings,
    )


@router.get("/settings", response_class=HTMLResponse)
def settings_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/settings.html",
        active_page="settings",
        page_title="Account Settings",
        db=db,
        settings=settings,
    )
