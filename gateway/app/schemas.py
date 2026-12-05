"""Contrato HTTP (DTOs) compatible con la API de OpenAI /v1/chat/completions.

Ser compatible con OpenAI permite usar los SDKs oficiales, LangChain, LlamaIndex, etc.
apuntando simplemente `base_url` a este gateway.
"""

from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.domain import ChatQuery, GenerationParams, Message


class ChatMessageIn(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(min_length=1)


class ChatCompletionRequest(BaseModel):
    model: str | None = Field(default=None, description="Si se omite, se usa el modelo por defecto")
    messages: list[ChatMessageIn] = Field(min_length=1)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    top_p: float = Field(default=1.0, gt=0.0, le=1.0)
    max_tokens: int | None = Field(default=None, gt=0)
    stop: str | list[str] | None = None
    stream: bool = False

    @field_validator("stop")
    @classmethod
    def _normalize_stop(cls, v: str | list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return [v] if isinstance(v, str) else v

    def to_query(self, model: str, max_tokens_limit: int) -> ChatQuery:
        max_tokens = min(self.max_tokens or max_tokens_limit, max_tokens_limit)
        return ChatQuery(
            model=model,
            messages=[Message(role=m.role, content=m.content) for m in self.messages],
            params=GenerationParams(
                temperature=self.temperature,
                top_p=self.top_p,
                max_tokens=max_tokens,
                stop=list(self.stop or []),
            ),
        )


class ChatMessageOut(BaseModel):
    role: Literal["assistant"] = "assistant"
    content: str


class Choice(BaseModel):
    index: int = 0
    message: ChatMessageOut
    finish_reason: str


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class ChatCompletionResponse(BaseModel):
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: list[Choice]
    usage: Usage


class ModelCard(BaseModel):
    id: str
    object: Literal["model"] = "model"
    owned_by: str = "open-source"


class ModelList(BaseModel):
    object: Literal["list"] = "list"
    data: list[ModelCard]


class ErrorBody(BaseModel):
    message: str
    type: str
    code: int


class ErrorResponse(BaseModel):
    error: ErrorBody
