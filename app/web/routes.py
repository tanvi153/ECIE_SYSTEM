"""
Jinja2 Server-Side Rendered Page Routes for the E-CIE Merchant SaaS Dashboard.

Every protected page redirects unauthenticated browsers to `/login?next=<path>`
and enforces RBAC (`admin` only for `/admin/overview`).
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
) -> Optional[MerchantAccount]:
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
                "error_message": "Your merchant account does not have permission to view the global marketplace overview.",
            },
            status_code=403,
        )

    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context={
            "current_user": user,
            "active_page": active_page,
            "page_title": page_title,
        },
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
        target = "/admin/overview" if user.role == "admin" else "/dashboard"
        return RedirectResponse(url=target, status_code=302)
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


@router.get("/admin/overview", response_class=HTMLResponse)
def admin_overview_page(request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_app_settings)):
    return _render_protected(
        request,
        template_name="pages/admin_overview.html",
        active_page="admin_overview",
        page_title="Global Marketplace Overview",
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
