"""
Centralized Exception Classes and FastAPI Exception Handlers.

Returns a consistent JSON error envelope for API requests:
    {
        "error": {
            "code": "<error_code>",
            "message": "<human_readable_message>",
            "details": <optional_details>,
            "request_id": "<request_id_or_null>"
        }
    }
"""

from typing import Any, Optional

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger

logger = get_logger("app.exceptions")


class AppException(Exception):
    """Base application exception mapped to structured HTTP error responses."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        code: str = "internal_error",
        details: Optional[Any] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details


class NotFoundError(AppException):
    def __init__(self, message: str = "Requested resource was not found.", details: Any = None) -> None:
        super().__init__(message, status_code=status.HTTP_404_NOT_FOUND, code="not_found", details=details)


class UnauthorizedError(AppException):
    def __init__(self, message: str = "Authentication required.", details: Any = None) -> None:
        super().__init__(message, status_code=status.HTTP_401_UNAUTHORIZED, code="unauthorized", details=details)


class ForbiddenError(AppException):
    def __init__(self, message: str = "You do not have permission to perform this action.", details: Any = None) -> None:
        super().__init__(message, status_code=status.HTTP_403_FORBIDDEN, code="forbidden", details=details)


class ValidationAppError(AppException):
    def __init__(self, message: str = "Invalid request input.", details: Any = None) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="validation_error",
            details=details,
        )


class ConflictError(AppException):
    def __init__(self, message: str = "Resource conflict.", details: Any = None) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_409_CONFLICT,
            code="conflict",
            details=details,
        )


class NotImplementedFeatureError(AppException):
    def __init__(self, message: str = "This capability is scheduled for Phase 6 migration.", details: Any = None) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_501_NOT_IMPLEMENTED,
            code="not_implemented",
            details=details,
        )


class ServiceUnavailableError(AppException):
    def __init__(self, message: str = "Service temporarily unavailable.", details: Any = None) -> None:
        super().__init__(
            message,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="service_unavailable",
            details=details,
        )


def _error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: Optional[Any] = None,
) -> JSONResponse:
    request_id = getattr(request.state, "request_id", None)
    payload = {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }
    headers = {"X-Request-ID": request_id} if request_id else None
    return JSONResponse(status_code=status_code, content=payload, headers=headers)


def register_exception_handlers(app: FastAPI) -> None:
    """Attaches centralized exception handlers to the FastAPI instance."""

    @app.exception_handler(AppException)
    async def handle_app_exception(request: Request, exc: AppException) -> JSONResponse:
        logger.warning(
            "AppException [%s] %s %s -> %s: %s",
            exc.code,
            request.method,
            request.url.path,
            exc.status_code,
            exc.message,
        )
        return _error_response(
            request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code_map = {
            400: "bad_request",
            401: "unauthorized",
            403: "forbidden",
            404: "not_found",
            405: "method_not_allowed",
            409: "conflict",
            413: "payload_too_large",
            429: "rate_limited",
        }
        code = code_map.get(exc.status_code, f"http_{exc.status_code}")
        message = str(exc.detail) if exc.detail else "HTTP error occurred."
        return _error_response(request, status_code=exc.status_code, code=code, message=message)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors = [
            {
                "loc": list(err.get("loc", ())),
                "msg": err.get("msg", "Invalid value"),
                "type": err.get("type", "value_error"),
            }
            for err in exc.errors()
        ]
        return _error_response(
            request,
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="validation_error",
            message="Request validation failed.",
            details=sanitized_errors,
        )

    @app.exception_handler(Exception)
    async def handle_unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.exception(
            "Unhandled exception [request_id=%s] %s %s",
            request_id,
            request.method,
            request.url.path,
            exc_info=exc,
        )
        return _error_response(
            request,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="internal_server_error",
            message="An unexpected internal server error occurred.",
            details=None,
        )
