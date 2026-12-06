"""Endpoints OpenAI-compatible: /v1/chat/completions y /v1/models."""

import json
import time
import uuid
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.deps import GuardrailsDep, ServiceDep, SettingsDep, verify_api_key
from app.backends.base import BackendError
from app.domain import ChatQuery
from app.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessageOut,
    Choice,
    ModelCard,
    ModelList,
    Usage,
)
from app.services.guardrails import Guardrails
from app.services.llm_service import LLMService

router = APIRouter(prefix="/v1", tags=["llm"], dependencies=[Depends(verify_api_key)])


@router.get("/models", response_model=ModelList)
async def list_models(service: ServiceDep) -> ModelList:
    available = set(await service.backend.list_models())
    # Solo exponemos los modelos permitidos que realmente están cargados en el backend.
    ids = [m for m in service.allowed_models if m in available] or sorted(available)
    return ModelList(data=[ModelCard(id=m) for m in ids])


@router.post("/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions(
    body: ChatCompletionRequest,
    service: ServiceDep,
    settings: SettingsDep,
    guardrails: GuardrailsDep,
):
    guardrails.check_input([m.content or "" for m in body.messages])
    prompt_chars = sum(len(m.content or "") for m in body.messages)
    model = service.resolve_model(
        body.model,
        prompt_chars=prompt_chars,
        max_tokens=body.max_tokens,
    )
    query = body.to_query(model, settings.max_tokens_limit)
    completion_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())

    if body.stream:
        await service.reserve_slot()  # 429 inmediato si no hay capacidad
        return StreamingResponse(
            _sse(service, query, completion_id, created, guardrails),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    result = await service.complete(query)
    content = guardrails.filter_output(result.content)
    return ChatCompletionResponse(
        id=completion_id,
        created=created,
        model=result.model,
        choices=[
            Choice(
                message=ChatMessageOut(content=content),
                finish_reason=result.finish_reason,
            )
        ],
        usage=Usage(
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.prompt_tokens + result.completion_tokens,
        ),
    )


async def _sse(
    service: LLMService,
    query: ChatQuery,
    completion_id: str,
    created: int,
    guardrails: Guardrails,
) -> AsyncIterator[str]:
    def event(delta: dict, finish: str | None = None, usage: dict | None = None) -> str:
        chunk = {
            "id": completion_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": query.model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}],
        }
        if usage:
            chunk["usage"] = usage
        return f"data: {json.dumps(chunk, ensure_ascii=False)}\n\n"

    yield event({"role": "assistant"})
    try:
        async for chunk in service.stream(query):
            if chunk.delta:
                yield event({"content": guardrails.filter_output(chunk.delta)})
            if chunk.finish_reason:
                yield event(
                    {},
                    finish=chunk.finish_reason,
                    usage={
                        "prompt_tokens": chunk.prompt_tokens,
                        "completion_tokens": chunk.completion_tokens,
                        "total_tokens": chunk.prompt_tokens + chunk.completion_tokens,
                    },
                )
    except BackendError as exc:
        # Los headers ya se enviaron: reportamos el error dentro del stream.
        err = {"error": {"message": str(exc), "type": "backend_error", "code": exc.status_code}}
        yield f"data: {json.dumps(err)}\n\n"
    yield "data: [DONE]\n\n"
