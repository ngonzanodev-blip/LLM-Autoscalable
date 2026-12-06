"""Composition root: arma la aplicación e inyecta dependencias."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from prometheus_client import make_asgi_app

from app.api.errors import register_exception_handlers
from app.api.middleware import RequestContextMiddleware
from app.api.routes import chat, health, ui_config
from app.backends.base import LLMBackend
from app.backends.factory import build_backend
from app.core.config import Settings, get_settings
from app.core.limiter import ConcurrencyLimiter
from app.core.logging import setup_logging
from app.services.guardrails import Guardrails
from app.services.llm_service import LLMService

_STATIC = Path(__file__).resolve().parent / "static"
_UI = _STATIC / "index.html"

log = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, backend: LLMBackend | None = None) -> FastAPI:
    settings = settings or get_settings()
    setup_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        llm_backend = backend or build_backend(settings)
        app.state.llm_service = LLMService(
            backend=llm_backend,
            limiter=ConcurrencyLimiter(settings.max_concurrency, settings.queue_timeout_s),
            default_model=settings.default_model,
            allowed_models=settings.allowed_models,
            model_aliases=settings.model_aliases,
            router_enabled=settings.router_enabled,
            router_default_auto=settings.router_default_auto,
            router_small_model=settings.router_small_model,
            router_large_model=settings.router_large_model,
            router_char_threshold=settings.router_char_threshold,
            router_max_tokens_threshold=settings.router_max_tokens_threshold,
        )
        app.state.guardrails = Guardrails(
            enabled=settings.guardrails_enabled,
            max_prompt_chars=settings.max_prompt_chars,
            extra_block_patterns=settings.guardrail_block_patterns,
        )
        log.info(
            "startup",
            extra={
                "extra_fields": {
                    "backend": settings.backend,
                    "backend_url": settings.backend_url,
                    "version": settings.app_version,
                }
            },
        )
        yield
        await llm_backend.aclose()
        log.info("shutdown")

    app = FastAPI(
        title="LLM Gateway",
        version=settings.app_version,
        description="API OpenAI-compatible sobre modelos open-source",
        lifespan=lifespan,
        docs_url=None if settings.environment == "prod" else "/docs",
    )
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(ui_config.router)
    app.include_router(chat.router)

    @app.get("/", include_in_schema=False)
    @app.get("/ui", include_in_schema=False)
    async def chat_ui() -> FileResponse:
        return FileResponse(_UI, media_type="text/html; charset=utf-8")

    app.mount("/metrics", make_asgi_app())
    return app


app = create_app()
