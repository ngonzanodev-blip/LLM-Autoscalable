"""Config pública para la UI (sin auth): entorno, GPU listo, URL sugerida, KPIs."""

from fastapi import APIRouter

from app.api.deps import SettingsDep
from app.core.metrics import reset_kpi_window, snapshot_kpis

router = APIRouter(tags=["ui"])


@router.get("/ui/config")
async def ui_config(settings: SettingsDep) -> dict:
    return {
        "environment": settings.environment,
        "version": settings.app_version,
        "gpu_enabled": settings.gpu_enabled,
        "gpu_status": "ready" if settings.gpu_enabled else "pending_quota",
        "default_model": settings.default_model,
        "public_api_url": settings.public_api_url.rstrip("/"),
        "auth_required": bool(settings.api_keys),
        "cost_usd_per_hour": settings.cost_usd_per_hour,
    }


@router.get("/ui/kpis")
async def ui_kpis(settings: SettingsDep) -> dict:
    """Latencia P50/P90/P99, tok/s, throughput, errores y $/h para el front."""
    return snapshot_kpis(cost_usd_per_hour=settings.cost_usd_per_hour)


@router.post("/ui/kpis/reset")
async def ui_kpis_reset(settings: SettingsDep) -> dict:
    """Reinicia la ventana de KPIs (botón Limpiar chat en la UI)."""
    reset_kpi_window()
    return snapshot_kpis(cost_usd_per_hour=settings.cost_usd_per_hour)
