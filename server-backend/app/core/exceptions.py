"""
Unified Exception Handlers and X-Request-ID / Latency Middleware.
Ensures EVERY error response obeys {code, message, data, request_id}.
"""
from __future__ import annotations

import logging
import time
import uuid

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.responses import ApiError, current_request_id

logger = logging.getLogger("silverguard")

STATUS_DEFAULT_CODE = {
    400: "BAD_REQUEST",
    401: "AUTH_TOKEN_INVALID",
    403: "RBAC_FORBIDDEN",
    404: "RESOURCE_NOT_FOUND",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    500: "INTERNAL_SERVER_ERROR",
}


def register_middleware_and_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id_and_timing(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = current_request_id.set(req_id)
        start = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            current_request_id.reset(token)
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = req_id
        response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
        logger.info("%s %s -> %s (%.2fms) [%s]", request.method, request.url.path, response.status_code, elapsed_ms, req_id)
        return response

    @app.exception_handler(ApiError)
    async def api_error_handler(_request: Request, exc: ApiError):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": exc.code,
                "message": exc.message,
                "data": exc.data,
                "request_id": current_request_id.get() or "",
            },
        )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(_request: Request, exc: HTTPException):
        code = STATUS_DEFAULT_CODE.get(exc.status_code, "BAD_REQUEST")
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "code": code,
                "message": str(exc.detail),
                "data": None,
                "request_id": current_request_id.get() or "",
            },
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(_request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=422,
            content={
                "code": "VALIDATION_ERROR",
                "message": "请求参数校验失败",
                "data": exc.errors(),
                "request_id": current_request_id.get() or "",
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={
                "code": "INTERNAL_SERVER_ERROR",
                "message": "服务器内部错误",
                "data": None,
                "request_id": current_request_id.get() or "",
            },
        )
