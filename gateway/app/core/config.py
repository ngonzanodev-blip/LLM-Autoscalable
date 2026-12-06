"""Configuración 12-factor: todo se inyecta por variables de entorno (prefijo LLM_).

En Kubernetes llega vía ConfigMap (no sensible) y Secret (API keys).
Las listas se pasan como JSON, p.ej.:  LLM_ALLOWED_MODELS='["llama3.2","mistral"]'
"""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LLM_", env_file=".env", extra="ignore")

    # --- App ---
    app_name: str = "llm-gateway"
    environment: Literal["local", "dev", "staging", "prod"] = "local"
    log_level: str = "INFO"
    # Versión desplegada; útil para distinguir stable vs canary en logs/métricas.
    app_version: str = "1.0.0"

    # --- Backend de inferencia ---
    # "ollama": API nativa de Ollama. "openai": servidor OpenAI-compatible (vLLM, TGI...).
    backend: Literal["ollama", "openai"] = "ollama"
    backend_url: str = "http://localhost:11434"
    backend_api_key: SecretStr | None = None
    default_model: str = "llama3.2"
    # Familias open-source soportadas: Llama 3, Gemma, Mistral, Qwen.
    allowed_models: list[str] = ["llama3.2", "llama3.1", "gemma3:4b", "mistral", "qwen2.5:7b"]
    # Nombres cortos que aceptan los clientes -> tag real del modelo.
    model_aliases: dict[str, str] = {
        "llama3": "llama3.2",
        "gemma": "gemma3:4b",
        "mistral": "mistral",
        "qwen": "qwen2.5:7b",
        "auto": "auto",  # Inference Router: small → large según contexto
    }

    # --- Inference Router (small → large) ---
    # Si el cliente pide model=auto (o lo omite con router_default_auto), el gateway
    # elige un modelo pequeño o grande según tamaño del prompt y max_tokens.
    router_enabled: bool = True
    router_default_auto: bool = False
    router_small_model: str = "llama3.2"
    router_large_model: str = "qwen2.5:7b"
    # Umbrales: por encima → large (más capacidad, más costo/latencia).
    router_char_threshold: int = 800
    router_max_tokens_threshold: int = 256

    # --- Resiliencia ---
    connect_timeout_s: float = 5.0
    request_timeout_s: float = 300.0
    # Peticiones simultáneas por pod. Debe alinearse con la capacidad del backend
    # (OLLAMA_NUM_PARALLEL x réplicas de inference / réplicas de gateway).
    max_concurrency: int = 32
    # Tiempo máximo esperando un slot libre antes de responder 429 (backpressure).
    queue_timeout_s: float = 2.0
    max_tokens_limit: int = 4096
    # Efficient Context: tope de caracteres de prompt (además del cap de max_tokens).
    max_prompt_chars: int = 32_000

    # --- Guardrail Pattern (Shielding) ---
    guardrails_enabled: bool = True
    # Patrones regex extra (JSON list) para bloquear prompts, p.ej. '["forbidden-term"]'.
    guardrail_block_patterns: list[str] = []

    # --- GPU / UI ---
    # true cuando el cluster tiene nodos GPU (ENABLE_GPU=true). La UI habilita el perfil GPU.
    gpu_enabled: bool = False
    # URL pública sugerida en el selector "AWS" del front (nip.io / dominio).
    public_api_url: str = "https://llm.3.12.10.204.nip.io"
    # Costo estimado $/h mostrado en la UI (cluster CPU ~0.48; GPU suma g5).
    cost_usd_per_hour: float = 0.0

    # --- Seguridad ---
    # Lista vacía = auth deshabilitada (solo para local).
    api_keys: list[SecretStr] = []


@lru_cache
def get_settings() -> Settings:
    return Settings()
