"""Adapter para Ollama (API nativa /api/chat, streaming NDJSON)."""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.backends.base import BackendError, BackendUnavailableError, LLMBackend
from app.domain import ChatQuery, ChatResult, StreamChunk


def _payload(query: ChatQuery, stream: bool) -> dict[str, Any]:
    options: dict[str, Any] = {
        "temperature": query.params.temperature,
        "top_p": query.params.top_p,
    }
    if query.params.max_tokens is not None:
        options["num_predict"] = query.params.max_tokens
    if query.params.stop:
        options["stop"] = query.params.stop
    return {
        "model": query.model,
        "messages": [{"role": m.role, "content": m.content} for m in query.messages],
        "stream": stream,
        "options": options,
    }


def _finish_reason(data: dict[str, Any]) -> str:
    return "length" if data.get("done_reason") == "length" else "stop"


def _generation_seconds(data: dict[str, Any]) -> float | None:
    # Ollama reporta eval_duration (decodificación) en nanosegundos.
    ns = data.get("eval_duration")
    return ns / 1e9 if ns else None


class OllamaBackend(LLMBackend):
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def chat(self, query: ChatQuery) -> ChatResult:
        try:
            resp = await self._client.post("/api/chat", json=_payload(query, stream=False))
        except httpx.TransportError as exc:
            raise BackendUnavailableError(str(exc)) from exc
        _raise_for_status(resp)
        data = resp.json()
        return ChatResult(
            model=query.model,
            content=data.get("message", {}).get("content", ""),
            finish_reason=_finish_reason(data),
            prompt_tokens=data.get("prompt_eval_count", 0),
            completion_tokens=data.get("eval_count", 0),
            generation_seconds=_generation_seconds(data),
        )

    async def stream_chat(self, query: ChatQuery) -> AsyncIterator[StreamChunk]:
        try:
            async with self._client.stream(
                "POST", "/api/chat", json=_payload(query, stream=True)
            ) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    _raise_for_status(resp)
                async for line in resp.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if err := data.get("error"):
                        raise BackendError(err)
                    if data.get("done"):
                        yield StreamChunk(
                            delta="",
                            finish_reason=_finish_reason(data),
                            prompt_tokens=data.get("prompt_eval_count", 0),
                            completion_tokens=data.get("eval_count", 0),
                            generation_seconds=_generation_seconds(data),
                        )
                        return
                    yield StreamChunk(delta=data.get("message", {}).get("content", ""))
        except httpx.TransportError as exc:
            raise BackendUnavailableError(str(exc)) from exc

    async def list_models(self) -> list[str]:
        try:
            resp = await self._client.get("/api/tags")
        except httpx.TransportError as exc:
            raise BackendUnavailableError(str(exc)) from exc
        _raise_for_status(resp)
        return [m["name"].removesuffix(":latest") for m in resp.json().get("models", [])]

    async def health(self) -> bool:
        try:
            resp = await self._client.get("/api/tags", timeout=2.0)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    async def aclose(self) -> None:
        await self._client.aclose()


def _raise_for_status(resp: httpx.Response) -> None:
    if resp.status_code < 400:
        return
    try:
        detail = resp.json().get("error", resp.text)
    except ValueError:
        detail = resp.text
    # 404 en Ollama = modelo no encontrado -> lo propagamos como 404.
    status = 404 if resp.status_code == 404 else 502
    raise BackendError(f"Ollama error {resp.status_code}: {detail}", status_code=status)
