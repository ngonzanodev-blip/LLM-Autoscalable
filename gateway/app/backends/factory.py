"""Construye el adapter de backend según la configuración."""

import httpx

from app.backends.base import LLMBackend
from app.backends.ollama import OllamaBackend
from app.backends.openai_compat import OpenAICompatBackend
from app.core.config import Settings


def build_backend(settings: Settings) -> LLMBackend:
    headers = {}
    if settings.backend_api_key:
        headers["Authorization"] = f"Bearer {settings.backend_api_key.get_secret_value()}"

    # Un único cliente con pool de conexiones reutilizable (keep-alive) por proceso.
    client = httpx.AsyncClient(
        base_url=settings.backend_url,
        headers=headers,
        timeout=httpx.Timeout(settings.request_timeout_s, connect=settings.connect_timeout_s),
        limits=httpx.Limits(
            max_connections=settings.max_concurrency * 2,
            max_keepalive_connections=settings.max_concurrency,
        ),
    )
    if settings.backend == "ollama":
        return OllamaBackend(client)
    return OpenAICompatBackend(client)
