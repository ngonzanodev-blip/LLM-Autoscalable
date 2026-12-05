from collections.abc import AsyncIterator

import pytest
from fastapi.testclient import TestClient

from app.backends.base import BackendUnavailableError, LLMBackend
from app.core.config import Settings
from app.domain import ChatQuery, ChatResult, StreamChunk
from app.main import create_app


class FakeBackend(LLMBackend):
    def __init__(self) -> None:
        self.healthy = True
        self.fail = False
        self.last_query: ChatQuery | None = None

    async def chat(self, query: ChatQuery) -> ChatResult:
        self.last_query = query
        if self.fail:
            raise BackendUnavailableError()
        return ChatResult(model=query.model, content="hola", prompt_tokens=3, completion_tokens=1)

    async def stream_chat(self, query: ChatQuery) -> AsyncIterator[StreamChunk]:
        for tok in ["ho", "la"]:
            yield StreamChunk(delta=tok)
        yield StreamChunk(delta="", finish_reason="stop", prompt_tokens=3, completion_tokens=2)

    async def list_models(self) -> list[str]:
        return ["llama3.2", "phi3", "other"]

    async def health(self) -> bool:
        return self.healthy


@pytest.fixture
def backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def make_client(backend: FakeBackend):
    def _make(**overrides) -> TestClient:
        settings = Settings(_env_file=None, allowed_models=["llama3.2", "phi3"], **overrides)
        app = create_app(settings=settings, backend=backend)
        from app.core.config import get_settings

        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    return _make


@pytest.fixture
def client(make_client) -> TestClient:
    with make_client() as c:
        yield c
