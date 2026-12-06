"""Caso de uso: completar un chat.

Orquesta validación de modelo, concurrencia, métricas y delega al backend.
No sabe nada de HTTP ni del motor de inferencia concreto.
"""

import logging
import time
from collections.abc import AsyncIterator

from app.backends.base import LLMBackend
from app.core.limiter import ConcurrencyLimiter
from app.core.metrics import (
    GENERATION_TPS,
    REQUEST_LATENCY,
    REQUESTS,
    TIME_TO_FIRST_TOKEN,
    TOKENS,
)
from app.domain import ChatQuery, ChatResult, StreamChunk

log = logging.getLogger(__name__)


class ModelNotAllowedError(Exception):
    pass


class LLMService:
    def __init__(
        self,
        backend: LLMBackend,
        limiter: ConcurrencyLimiter,
        default_model: str,
        allowed_models: list[str],
        model_aliases: dict[str, str] | None = None,
        *,
        router_enabled: bool = False,
        router_default_auto: bool = False,
        router_small_model: str = "llama3.2",
        router_large_model: str = "qwen2.5:7b",
        router_char_threshold: int = 800,
        router_max_tokens_threshold: int = 256,
    ) -> None:
        self._backend = backend
        self._limiter = limiter
        self._default_model = default_model
        self._allowed = set(allowed_models)
        self._aliases = model_aliases or {}
        self._router_enabled = router_enabled
        self._router_default_auto = router_default_auto
        self._router_small = router_small_model
        self._router_large = router_large_model
        self._router_char_threshold = router_char_threshold
        self._router_max_tokens_threshold = router_max_tokens_threshold

    @property
    def backend(self) -> LLMBackend:
        return self._backend

    @property
    def allowed_models(self) -> list[str]:
        return sorted(self._allowed)

    @property
    def aliases(self) -> dict[str, str]:
        return dict(self._aliases)

    def resolve_model(
        self,
        requested: str | None,
        *,
        prompt_chars: int = 0,
        max_tokens: int | None = None,
    ) -> str:
        """Resuelve alias y, si aplica, el Inference Router (auto → small|large)."""
        raw = requested
        if raw is None and self._router_enabled and self._router_default_auto:
            raw = "auto"
        model = (raw or self._default_model).removesuffix(":latest")
        model = self._aliases.get(model, model)

        if self._router_enabled and model == "auto":
            use_large = (
                prompt_chars >= self._router_char_threshold
                or (max_tokens is not None and max_tokens >= self._router_max_tokens_threshold)
            )
            model = self._router_large if use_large else self._router_small
            log.info(
                "inference_router",
                extra={
                    "extra_fields": {
                        "tier": "large" if use_large else "small",
                        "model": model,
                        "prompt_chars": prompt_chars,
                        "max_tokens": max_tokens,
                    }
                },
            )

        if self._allowed and model not in self._allowed:
            raise ModelNotAllowedError(model)
        return model

    async def complete(self, query: ChatQuery) -> ChatResult:
        # Los rechazos por saturación (429) se cuentan aparte en llm_rejected_requests_total,
        # igual que en streaming: no son errores del servicio.
        await self._limiter.acquire()
        start = time.perf_counter()
        status = "error"
        try:
            try:
                result = await self._backend.chat(query)
            finally:
                self._limiter.release()
            status = "ok"
            _record_tokens(
                query.model,
                result.prompt_tokens,
                result.completion_tokens,
                result.generation_seconds or (time.perf_counter() - start),
            )
            return result
        finally:
            REQUESTS.labels(query.model, status, "false").inc()
            REQUEST_LATENCY.labels(query.model, "false").observe(time.perf_counter() - start)

    async def reserve_slot(self) -> None:
        """Reserva capacidad ANTES de abrir el stream para poder responder 429 a tiempo."""
        await self._limiter.acquire()

    async def stream(self, query: ChatQuery) -> AsyncIterator[StreamChunk]:
        """Requiere haber llamado a reserve_slot(); libera el slot al terminar."""
        start = time.perf_counter()
        first_token_at: float | None = None
        status = "error"
        try:
            async for chunk in self._backend.stream_chat(query):
                if first_token_at is None and chunk.delta:
                    first_token_at = time.perf_counter()
                    TIME_TO_FIRST_TOKEN.labels(query.model).observe(first_token_at - start)
                if chunk.finish_reason:
                    # Sin dato del motor: tiempo desde el primer token (fase de decodificación).
                    fallback = time.perf_counter() - (first_token_at or start)
                    _record_tokens(
                        query.model,
                        chunk.prompt_tokens,
                        chunk.completion_tokens,
                        chunk.generation_seconds or fallback,
                    )
                yield chunk
            status = "ok"
        finally:
            self._limiter.release()
            REQUESTS.labels(query.model, status, "true").inc()
            REQUEST_LATENCY.labels(query.model, "true").observe(time.perf_counter() - start)


def _record_tokens(model: str, prompt: int, completion: int, gen_seconds: float) -> None:
    TOKENS.labels(model, "prompt").inc(prompt)
    TOKENS.labels(model, "completion").inc(completion)
    if completion > 0 and gen_seconds > 0:
        GENERATION_TPS.labels(model).observe(completion / gen_seconds)
