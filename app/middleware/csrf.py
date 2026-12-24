"""
Same-Origin / CSRF Protection Middleware for Cookie-Authenticated API Mutations.

Checks `Origin` and `Sec-Fetch-Site` headers on state-changing requests under
`/api/v1/*` whenever authentication relies on cookies (Bearer-header API clients
and safe GET/HEAD/OPTIONS requests are unaffected).
"""

from typing import Callable, Iterable, Set
from urllib.parse import urlparse

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

STATE_CHANGING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _normalize_origin(raw: str) -> str:
    parsed = urlparse(raw.strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


class CSRFOriginMiddleware(BaseHTTPMiddleware):
    """Blocks cross-site cookie-authenticated mutations."""

    def __init__(
        self,
        app,
        *,
        session_cookie_name: str,
        allowed_origins: Iterable[str],
    ) -> None:
        super().__init__(app)
        self.session_cookie_name = session_cookie_name
        self.allowed_origins: Set[str] = {
            norm for origin in allowed_origins if (norm := _normalize_origin(origin))
        }

    def _is_trusted_origin(self, request: Request, origin_header: str) -> bool:
        normalized = _normalize_origin(origin_header)
        if not normalized:
            return False
        if normalized in self.allowed_origins:
            return True
        req_origin = f"{request.url.scheme.lower()}://{request.url.netloc.lower()}"
        return normalized == req_origin

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if (
            request.method in STATE_CHANGING_METHODS
            and request.url.path.startswith("/api/v1/")
            and self.session_cookie_name in request.cookies
            and not request.headers.get("Authorization", "").lower().startswith("bearer ")
        ):
            fetch_site = request.headers.get("Sec-Fetch-Site", "").strip().lower()
            origin = request.headers.get("Origin", "").strip()

            blocked = False
            if fetch_site == "cross-site":
                blocked = True
            elif origin and not self._is_trusted_origin(request, origin):
                blocked = True

            if blocked:
                request_id = getattr(request.state, "request_id", None)
                headers = {"X-Request-ID": request_id} if request_id else None
                return JSONResponse(
                    status_code=status.HTTP_403_FORBIDDEN,
                    headers=headers,
                    content={
                        "error": {
                            "code": "csrf_origin_mismatch",
                            "message": "Cross-site state-changing request rejected.",
                            "details": None,
                            "request_id": request_id,
                        }
                    },
                )

        return await call_next(request)
