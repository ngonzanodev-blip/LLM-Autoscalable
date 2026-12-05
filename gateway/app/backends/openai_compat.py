"""Adapter para servidores OpenAI-compatible (vLLM, TGI, llama.cpp server, LocalAI...).

Permite migrar a vLLM (mayor throughput en GPU) solo cambiando LLM_BACKEND=openai.
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.backends.base import BackendError, BackendUnavailableError, LLMBackend
from app.domain import ChatQuery, ChatResult, StreamChunk


def _payload(query: ChatQuery, stream: bool) -> dict[str, Any]:
    body: dict[str, Any] = {
        "model": query.model,
        "messages": [{"role": m.role, "content": m.content} for m in query.messages],
        "temperature": query.params.temperature,
        "top_p": query.params.top_p,
        "stream": stream,
    }
    if query.params.max_tokens is not None:
        body["max_tokens"] = query.params.max_tokens
    if query.params.stop:
        body["stop"] = query.params.stop
    if stream:
        body["stream_options"] = {"include_usage": True}
    return body


class OpenAICompatBackend(LLMBackend):
    def __init__(self, client: httpx.AsyncClient) -> None:
        self._client = client

    async def chat(self, query: ChatQuery) -> ChatResult:
        try:
            resp = await self._client.post("/v1/chat/completions", json=_payload(query, False))
        except httpx.TransportError as exc:
            raise BackendUnavailableError(str(exc)) from exc
        _raise_for_status(resp)
        data = resp.json()
        choice = data["choices"][0]
        usage = data.get("usage") or {}
        return ChatResult(
            model=query.model,
            content=choice["message"].get("content") or "",
            finish_reason=choice.get("finish_reason") or "stop",
            prompt_tokens=usage.get("prompt_tokens", 0),
            completion_tokens=usage.get("completion_tokens", 0),
        )

    async def stream_chat(self, query: ChatQuery) -> AsyncIterator[StreamChunk]:
        try:
            async with self._client.stream(
                "POST", "/v1/chat/completions", json=_payload(query, True)
            ) as resp:
                if resp.status_code >= 400:
                    await resp.aread()
                    _raise_for_status(resp)
                finish: str | None = None
                async for line in resp.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    raw = line.removeprefix("data:").strip()
                    if raw == "[DONE]":
                        break
                    data = json.loads(raw)
                    if usage := data.get("usage"):
                        yield StreamChunk(
                            delta="",
                            finish_reason=finish or "stop",
                            prompt_tokens=usage.get("prompt_tokens", 0),
                            completion_tokens=usage.get("completion_tokens", 0),
                        )
                        continue
                    for choice in data.get("choices", []):
                        finish = choice.get("finish_reason") or finish
                        delta = (choice.get("delta") or {}).get("content") or ""
                        if delta:
                            yield StreamChunk(delta=delta)
        except httpx.TransportError as exc:
            raise BackendUnavailableError(str(exc)) from exc

    async def list_models(self) -> list[str]:
        try:
            resp = await self._client.get("/v1/models")
        except httpx.TransportError as exc:
            raise BackendUnavailableError(str(exc)) from exc
        _raise_for_status(resp)
        return [m["id"] for m in resp.json().get("data", [])]

    async def health(self) -> bool:
        try:
            resp = await self._client.get("/v1/models", timeout=2.0)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    async def aclose(self) -> None:
        await self._client.aclose()


def _raise_for_status(resp: httpx.Response) -> None:
    if resp.status_code >= 400:
        status = 404 if resp.status_code == 404 else 502
        raise BackendError(f"Backend error {resp.status_code}: {resp.text}", status_code=status)
