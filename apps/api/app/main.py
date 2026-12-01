"""FastAPI application factory."""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import AppError, Conflict
from app.core.logging import configure_logging
from app.core.rate_limit import retry_after_header
from app.db.session import SessionLocal

log = logging.getLogger("cgos.app")


def create_app() -> FastAPI:
    settings = get_settings()
    if settings.storage_backend != "local":
        raise RuntimeError(
            f"storage_backend={settings.storage_backend!r} is not implemented; only the local backend is available"
        )
    configure_logging("DEBUG" if settings.debug else "INFO")
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs" if settings.app_env != "prod" else None,
        openapi_url="/openapi.json" if settings.app_env != "prod" else None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-Id"],
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-Id"] = request_id
        return response

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError) -> Response:
        limited = retry_after_header(request, exc)
        if limited is not None:
            return limited
        return JSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
        def serializable(error: dict) -> dict:
            cleaned = dict(error)
            ctx = cleaned.get("ctx")
            if isinstance(ctx, dict):
                cleaned["ctx"] = {
                    key: (str(value) if isinstance(value, Exception) else value) for key, value in ctx.items()
                }
            return cleaned

        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "请求参数校验失败",
                    "details": {"errors": [serializable(error) for error in exc.errors()[:10]]},
                }
            },
        )

    @app.exception_handler(IntegrityError)
    async def integrity_handler(_request: Request, exc: IntegrityError) -> JSONResponse:
        log.warning("integrity error: %s", exc)
        return JSONResponse(status_code=409, content=Conflict("数据冲突，请刷新后重试").to_payload())

    @app.exception_handler(Exception)
    async def unhandled_handler(_request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        message = "服务内部错误" if settings.app_env == "prod" else f"{type(exc).__name__}: {exc}"
        return JSONResponse(status_code=500, content={"error": {"code": "INTERNAL_ERROR", "message": message, "details": {}}})

    app.include_router(api_router, prefix=settings.api_prefix)

    @app.get("/healthz", tags=["ops"])
    def healthz(response: Response) -> dict[str, object]:
        """Liveness + readiness in one.

        The body always explains which dependency failed; the status code is 503 when
        the database is down so orchestrators stop routing traffic here. Returning 200
        with ``db: down`` looks healthy to every probe that only reads the status code.
        """
        db_ok = True
        db_error: str | None = None
        try:
            with SessionLocal() as session:
                session.execute(text("SELECT 1"))
        except Exception as exc:  # report the reason, never the credentials
            db_ok = False
            db_error = type(exc).__name__
        if not db_ok:
            response.status_code = 503
        payload: dict[str, object] = {
            "status": "ok" if db_ok else "degraded",
            "db": "ok" if db_ok else "down",
            "provider": settings.llm_provider,
            "env": settings.app_env,
            "version": app.version,
        }
        if db_error:
            payload["db_error"] = db_error
        return payload

    return app


app = create_app()
