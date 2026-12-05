"""Probes de Kubernetes.

- /healthz (liveness): el proceso está vivo. NO depende del backend; si lo hiciera,
  una caída de la GPU reiniciaría en cascada todos los gateways.
- /readyz (readiness): el backend responde. Si no, el pod sale del Service y no recibe tráfico.
"""

from fastapi import APIRouter, Response, status

from app.api.deps import ServiceDep, SettingsDep

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def liveness(settings: SettingsDep) -> dict[str, str]:
    return {"status": "ok", "version": settings.app_version}


@router.get("/readyz")
async def readiness(service: ServiceDep, response: Response) -> dict[str, str]:
    if await service.backend.health():
        return {"status": "ready"}
    response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return {"status": "backend_unavailable"}
