import asyncio
import json

import httpx
import pytest

from app.backends.base import BackendError
from app.backends.ollama import OllamaBackend
from app.domain import ChatQuery, GenerationParams, Message

QUERY = ChatQuery(
    model="llama3.2",
    messages=[Message("user", "hola")],
    params=GenerationParams(max_tokens=5, stop=["\n"]),
)


def _backend(handler) -> OllamaBackend:
    return OllamaBackend(
        httpx.AsyncClient(base_url="http://ollama", transport=httpx.MockTransport(handler))
    )


def test_chat_maps_request_and_response():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen.update(json.loads(req.content))
        return httpx.Response(
            200,
            json={
                "message": {"content": "hi"},
                "done": True,
                "done_reason": "length",
                "prompt_eval_count": 7,
                "eval_count": 5,
            },
        )

    result = asyncio.run(_backend(handler).chat(QUERY))
    assert seen["options"]["num_predict"] == 5
    assert seen["options"]["stop"] == ["\n"]
    assert seen["stream"] is False
    assert result.content == "hi"
    assert result.finish_reason == "length"
    assert (result.prompt_tokens, result.completion_tokens) == (7, 5)


def test_stream_parses_ndjson():
    lines = [
        {"message": {"content": "ho"}, "done": False},
        {"message": {"content": "la"}, "done": False},
        {"done": True, "done_reason": "stop", "prompt_eval_count": 2, "eval_count": 2},
    ]
    body = "\n".join(json.dumps(x) for x in lines).encode()

    async def collect():
        return [
            c
            async for c in _backend(lambda r: httpx.Response(200, content=body)).stream_chat(QUERY)
        ]

    chunks = asyncio.run(collect())
    assert "".join(c.delta for c in chunks) == "hola"
    assert chunks[-1].finish_reason == "stop"


def test_model_not_found_maps_to_404():
    handler = lambda r: httpx.Response(404, json={"error": "model not found"})  # noqa: E731
    with pytest.raises(BackendError) as exc:
        asyncio.run(_backend(handler).chat(QUERY))
    assert exc.value.status_code == 404


def test_list_models_strips_latest():
    handler = lambda r: httpx.Response(  # noqa: E731
        200, json={"models": [{"name": "llama3.2:latest"}, {"name": "phi3:mini"}]}
    )
    assert asyncio.run(_backend(handler).list_models()) == ["llama3.2", "phi3:mini"]


def test_generation_seconds_from_eval_duration():
    handler = lambda r: httpx.Response(  # noqa: E731
        200,
        json={
            "message": {"content": "x"},
            "done": True,
            "eval_count": 50,
            "eval_duration": 2_000_000_000,
        },
    )
    result = asyncio.run(_backend(handler).chat(QUERY))
    assert result.generation_seconds == 2.0
