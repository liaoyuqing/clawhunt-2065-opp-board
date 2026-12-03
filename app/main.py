"""ASGI entrypoint. Import fails fast when configuration is incomplete."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import router
from app.config import get_settings
from app.errors import AppError


def create_app() -> FastAPI:
    get_settings()  # ConfigError aborts import/startup when env is incomplete
    application = FastAPI(title="Member Space Opportunity Board", version="1.0.0")

    @application.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details,
                }
            },
        )

    application.include_router(router)
    return application


app = create_app()
