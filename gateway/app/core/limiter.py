"""Control de concurrencia con backpressure.

Protege al backend GPU: si no hay slot libre en `queue_timeout_s`, se responde 429
con Retry-After en lugar de encolar indefinidamente (que dispararía timeouts en cascada).
Mientras tanto, el HPA ve subir `llm_inflight_requests` y agrega réplicas.
"""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.core.metrics import INFLIGHT, REJECTED


class OverloadedError(Exception):
    """No hay capacidad disponible en este momento."""


class ConcurrencyLimiter:
    def __init__(self, max_concurrency: int, queue_timeout_s: float) -> None:
        self._sem = asyncio.Semaphore(max_concurrency)
        self._timeout = queue_timeout_s

    async def acquire(self) -> None:
        try:
            await asyncio.wait_for(self._sem.acquire(), timeout=self._timeout)
        except TimeoutError as exc:
            REJECTED.inc()
            raise OverloadedError from exc
        INFLIGHT.inc()

    def release(self) -> None:
        INFLIGHT.dec()
        self._sem.release()

    @asynccontextmanager
    async def slot(self) -> AsyncIterator[None]:
        await self.acquire()
        try:
            yield
        finally:
            self.release()
