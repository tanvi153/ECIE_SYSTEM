"""
Request Logging & Request-ID Middleware.

Assigns a correlation ID (`X-Request-ID`) to every request and logs method,
path, HTTP status code, and processing latency in milliseconds.
"""

import time
import uuid
from typing import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.logging import get_logger

logger = get_logger("app.http")


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """Adds X-Request-ID and emits structured per-request timing logs."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        request_id = incoming_id[:64] if incoming_id else uuid.uuid4().hex
        request.state.request_id = request_id

        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000.0

        response.headers["X-Request-ID"] = request_id
        logger.info(
            "%s %s -> %d (%.2f ms) [req_id=%s]",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response
