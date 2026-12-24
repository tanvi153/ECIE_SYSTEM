"""
Sliding-Window In-Memory Rate Limiting Middleware.

Protects login endpoints against brute-force attacks and heavy ML inference /
file-upload routes against abuse without introducing external dependencies.
"""

from collections import defaultdict, deque
import math
import threading
import time
from typing import Callable, Deque, Dict, Optional, Tuple

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

INFERENCE_PATHS = {
    "/api/v1/sentiment/analyze",
    "/api/v1/audit/batch",
    "/api/v1/audit/upload",
    "/api/v1/audit/export",
    "/api/v1/recommendations/query",
}


class SlidingWindowLimiter:
    """Thread-safe per-key sliding-window rate limiter."""

    def __init__(self) -> None:
        self._buckets: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, *, limit: int, window_seconds: int = 60) -> Tuple[bool, int]:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            bucket = self._buckets[key]
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(bucket[0] + window_seconds - now))
                return False, retry_after
            bucket.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Applies per-IP sliding-window limits to login and compute-heavy API routes."""

    def __init__(
        self,
        app,
        *,
        enabled: bool = True,
        login_limit_per_min: int = 10,
        api_limit_per_min: int = 60,
        limiter: Optional[SlidingWindowLimiter] = None,
    ) -> None:
        super().__init__(app)
        self.enabled = enabled
        self.login_limit = login_limit_per_min
        self.api_limit = api_limit_per_min
        self.limiter = limiter or SlidingWindowLimiter()

    def _rule_for_request(self, method: str, path: str) -> Optional[Tuple[str, int]]:
        if method == "POST" and path in {"/api/v1/auth/login", "/api/v1/auth/register"}:
            return "auth", self.login_limit
        if method == "POST" and path in INFERENCE_PATHS:
            return "inference", self.api_limit
        return None

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        if not self.enabled:
            return await call_next(request)

        rule = self._rule_for_request(request.method, request.url.path)
        if rule is None:
            return await call_next(request)

        bucket_name, limit = rule
        client_ip = request.client.host if request.client else "unknown"
        allowed, retry_after = self.limiter.allow(f"{bucket_name}:{client_ip}", limit=limit, window_seconds=60)
        if not allowed:
            request_id = getattr(request.state, "request_id", None)
            headers = {"Retry-After": str(retry_after)}
            if request_id:
                headers["X-Request-ID"] = request_id
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                headers=headers,
                content={
                    "error": {
                        "code": "rate_limited",
                        "message": f"Too many requests. Please retry in {retry_after} second(s).",
                        "details": {"retry_after_seconds": retry_after},
                        "request_id": request_id,
                    }
                },
            )

        return await call_next(request)
