"""Traducción de excepciones de dominio a respuestas HTTP con formato de error OpenAI."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.backends.base import BackendError
from app.core.limiter import OverloadedError
from app.services.guardrails import GuardrailBlockedError
from app.services.llm_service import ModelNotAllowedError

log = logging.getLogger(__name__)


def _error(status: int, message: str, type_: str, headers: dict | None = None) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"error": {"message": message, "type": type_, "code": status}},
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(OverloadedError)
    async def _overloaded(_: Request, __: OverloadedError) -> JSONResponse:
        return _error(
            429, "Server at capacity, retry later", "rate_limit_error", {"Retry-After": "2"}
        )

    @app.exception_handler(ModelNotAllowedError)
    async def _model(_: Request, exc: ModelNotAllowedError) -> JSONResponse:
        return _error(404, f"Model '{exc}' is not available", "invalid_request_error")

    @app.exception_handler(GuardrailBlockedError)
    async def _guardrail(_: Request, exc: GuardrailBlockedError) -> JSONResponse:
        return _error(400, exc.reason, "guardrail_blocked")

    @app.exception_handler(BackendError)
    async def _backend(_: Request, exc: BackendError) -> JSONResponse:
        log.warning("backend error", extra={"extra_fields": {"error": str(exc)}})
        return _error(exc.status_code, str(exc), "backend_error")
