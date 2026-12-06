"""Dependencias FastAPI: inyección del servicio y autenticación por API key."""

import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import Settings, get_settings
from app.services.guardrails import Guardrails
from app.services.llm_service import LLMService

_bearer = HTTPBearer(auto_error=False)


def get_service(request: Request) -> LLMService:
    return request.app.state.llm_service


def get_guardrails(request: Request) -> Guardrails:
    return request.app.state.guardrails


def verify_api_key(
    settings: Annotated[Settings, Depends(get_settings)],
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    if not settings.api_keys:
        return  # auth deshabilitada (entorno local)
    token = creds.credentials if creds else ""
    # compare_digest evita ataques de timing.
    if not any(secrets.compare_digest(token, k.get_secret_value()) for k in settings.api_keys):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
            headers={"WWW-Authenticate": "Bearer"},
        )


ServiceDep = Annotated[LLMService, Depends(get_service)]
GuardrailsDep = Annotated[Guardrails, Depends(get_guardrails)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
