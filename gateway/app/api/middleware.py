"""Middleware ASGI puro (compatible con streaming): request-id + access log + métricas HTTP."""

import logging
import time
import uuid

from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.logging import request_id_ctx
from app.core.metrics import HTTP_REQUESTS

log = logging.getLogger("access")
_SKIP_LOG = {"/healthz", "/readyz", "/metrics"}


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope["headers"])
        rid = headers.get(b"x-request-id", b"").decode() or uuid.uuid4().hex
        token = request_id_ctx.set(rid)
        start = time.perf_counter()
        status_code = 500

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                message.setdefault("headers", []).append((b"x-request-id", rid.encode()))
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            path = scope["path"]
            route = scope.get("route")
            # Usamos el template de ruta para evitar explosión de cardinalidad en Prometheus.
            path_label = getattr(route, "path", path)
            HTTP_REQUESTS.labels(scope["method"], path_label, str(status_code)).inc()
            if path not in _SKIP_LOG:
                log.info(
                    "request",
                    extra={
                        "extra_fields": {
                            "method": scope["method"],
                            "path": path,
                            "status": status_code,
                            "duration_ms": round((time.perf_counter() - start) * 1000, 1),
                        }
                    },
                )
            request_id_ctx.reset(token)
