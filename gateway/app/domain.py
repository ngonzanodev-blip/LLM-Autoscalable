"""Modelos de dominio internos, independientes del proveedor y del protocolo HTTP."""

from dataclasses import dataclass, field
from typing import Literal

Role = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class GenerationParams:
    temperature: float = 0.7
    top_p: float = 1.0
    max_tokens: int | None = None
    stop: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ChatQuery:
    model: str
    messages: list[Message]
    params: GenerationParams = field(default_factory=GenerationParams)


@dataclass(frozen=True, slots=True)
class ChatResult:
    model: str
    content: str
    finish_reason: str = "stop"
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # Tiempo de decodificación reportado por el motor (para tokens/s reales del modelo).
    generation_seconds: float | None = None


@dataclass(frozen=True, slots=True)
class StreamChunk:
    delta: str
    finish_reason: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    generation_seconds: float | None = None
