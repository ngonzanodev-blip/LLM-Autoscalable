"""Puerto (interfaz) de backend de inferencia — patrón Ports & Adapters.

La API y el servicio dependen de esta abstracción, no de Ollama/vLLM concretos.
Cambiar de motor de inferencia = agregar un adapter, sin tocar la API.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.domain import ChatQuery, ChatResult, StreamChunk


class BackendError(Exception):
    """Error devuelto por el backend (4xx/5xx del motor)."""

    def __init__(self, message: str, status_code: int = 502) -> None:
        super().__init__(message)
        self.status_code = status_code


class BackendUnavailableError(BackendError):
    """El backend no responde (conexión/timeout)."""

    def __init__(self, message: str = "Inference backend unavailable") -> None:
        super().__init__(message, status_code=503)


class LLMBackend(ABC):
    @abstractmethod
    async def chat(self, query: ChatQuery) -> ChatResult: ...

    @abstractmethod
    def stream_chat(self, query: ChatQuery) -> AsyncIterator[StreamChunk]: ...

    @abstractmethod
    async def list_models(self) -> list[str]: ...

    @abstractmethod
    async def health(self) -> bool: ...

    async def aclose(self) -> None:  # noqa: B027 - hook opcional
        pass
