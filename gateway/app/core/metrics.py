"""Métricas Prometheus.

`llm_inflight_requests` es la señal principal de autoscaling: prometheus-adapter la
expone a la API custom.metrics.k8s.io y el HPA escala gateway e inference con ella.

KPIs (ver deploy/k8s/base/observability/prometheusrule.yaml):
  - Tokens/s servidos      <- llm_tokens_total{type="completion"} y llm_generation_tokens_per_second
  - Latencia P50/P90/P99   <- llm_request_duration_seconds / llm_time_to_first_token_seconds
  - Throughput (req/s)     <- llm_requests_total
"""

from __future__ import annotations

import time
from typing import Any

from prometheus_client import Counter, Gauge, Histogram

_PROCESS_START = time.monotonic()
# Ventana de KPIs para la UI (se reinicia con POST /ui/kpis/reset al limpiar chat).
_kpi_window_start = _PROCESS_START
_kpi_baseline: dict[str, Any] = {
    "req_ok": 0.0,
    "req_err": 0.0,
    "completion_tokens": 0.0,
    "gen_count": 0.0,
    "gen_sum": 0.0,
    "latency_buckets": {},
}

# Buckets densos para que histogram_quantile() dé P50/P90/P99 con buena resolución.
LATENCY_BUCKETS = (
    0.05, 0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5, 7.5, 10, 15, 20, 30, 45, 60, 90, 120, 300,
)  # fmt: skip
TPS_BUCKETS = (1, 2, 5, 10, 15, 20, 30, 40, 50, 75, 100, 150, 200, 300, 500)

REQUESTS = Counter(
    "llm_requests_total",
    "Peticiones LLM procesadas",
    ["model", "status", "stream"],
)
REQUEST_LATENCY = Histogram(
    "llm_request_duration_seconds",
    "Latencia total de la petición LLM",
    ["model", "stream"],
    buckets=LATENCY_BUCKETS,
)
TIME_TO_FIRST_TOKEN = Histogram(
    "llm_time_to_first_token_seconds",
    "Tiempo hasta el primer token (streaming)",
    ["model"],
    buckets=LATENCY_BUCKETS,
)
TOKENS = Counter(
    "llm_tokens_total",
    "Tokens procesados",
    ["model", "type"],  # type = prompt | completion
)
GENERATION_TPS = Histogram(
    "llm_generation_tokens_per_second",
    "Velocidad de decodificación por petición (tokens generados / tiempo de generación)",
    ["model"],
    buckets=TPS_BUCKETS,
)
INFLIGHT = Gauge(
    "llm_inflight_requests",
    "Peticiones LLM en curso en este pod (señal de HPA)",
)
REJECTED = Counter(
    "llm_rejected_requests_total",
    "Peticiones rechazadas por saturación (429)",
)
HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Peticiones HTTP",
    ["method", "path", "status"],
)


def _histogram_buckets(histogram: Histogram) -> dict[float, float]:
    buckets: dict[float, float] = {}
    for family in histogram.collect():
        for sample in family.samples:
            if sample.name.endswith("_bucket"):
                le = float(sample.labels["le"])
                buckets[le] = buckets.get(le, 0.0) + float(sample.value)
    return buckets


def _quantile_from_buckets(buckets: dict[float, float], q: float) -> float | None:
    if not 0 < q < 1 or not buckets:
        return None
    ordered = sorted(buckets.items(), key=lambda x: x[0])
    total = ordered[-1][1]
    if total <= 0:
        return None
    target = total * q
    prev_count = 0.0
    prev_le = 0.0
    for le, count in ordered:
        if count >= target:
            if le == float("inf"):
                return prev_le if prev_le > 0 else None
            if count == prev_count:
                return le
            frac = (target - prev_count) / (count - prev_count)
            return prev_le + (le - prev_le) * frac
        prev_count, prev_le = count, le
    return None


def _histogram_count_sum(histogram: Histogram) -> tuple[float, float]:
    count = 0.0
    total = 0.0
    for family in histogram.collect():
        for sample in family.samples:
            if sample.name.endswith("_count"):
                count += float(sample.value)
            elif sample.name.endswith("_sum"):
                total += float(sample.value)
    return count, total


def _request_totals() -> tuple[float, float]:
    req_ok = 0.0
    req_err = 0.0
    for family in REQUESTS.collect():
        for sample in family.samples:
            if sample.name.endswith("_created"):
                continue
            status = sample.labels.get("status", "")
            val = float(sample.value)
            if status in ("ok", "success"):
                req_ok += val
            elif status:
                req_err += val
    return req_ok, req_err


def _completion_tokens_total() -> float:
    total = 0.0
    for family in TOKENS.collect():
        for sample in family.samples:
            if sample.name.endswith("_created"):
                continue
            if sample.labels.get("type") == "completion":
                total += float(sample.value)
    return total


def _capture_kpi_baseline() -> dict[str, Any]:
    gen_count, gen_sum = _histogram_count_sum(GENERATION_TPS)
    req_ok, req_err = _request_totals()
    return {
        "req_ok": req_ok,
        "req_err": req_err,
        "completion_tokens": _completion_tokens_total(),
        "gen_count": gen_count,
        "gen_sum": gen_sum,
        "latency_buckets": _histogram_buckets(REQUEST_LATENCY),
    }


def reset_kpi_window() -> None:
    """Reinicia la ventana de KPIs de la UI (p. ej. al limpiar el chat)."""
    global _kpi_window_start, _kpi_baseline
    _kpi_window_start = time.monotonic()
    _kpi_baseline = _capture_kpi_baseline()


def snapshot_kpis(*, cost_usd_per_hour: float = 0.0) -> dict[str, Any]:
    """KPIs para la UI a partir de métricas in-process (desde el último reset de ventana)."""
    elapsed = max(time.monotonic() - _kpi_window_start, 1e-6)
    base = _kpi_baseline

    req_ok, req_err = _request_totals()
    req_ok = max(0.0, req_ok - float(base["req_ok"]))
    req_err = max(0.0, req_err - float(base["req_err"]))
    req_total = req_ok + req_err

    completion_tokens = max(0.0, _completion_tokens_total() - float(base["completion_tokens"]))
    gen_count, gen_sum = _histogram_count_sum(GENERATION_TPS)
    gen_count = max(0.0, gen_count - float(base["gen_count"]))
    gen_sum = max(0.0, gen_sum - float(base["gen_sum"]))

    tokens_per_second: float | None
    if gen_count > 0:
        tokens_per_second = gen_sum / gen_count
    elif completion_tokens > 0:
        tokens_per_second = completion_tokens / elapsed
    else:
        tokens_per_second = None

    throughput = req_total / elapsed if req_total else 0.0
    error_rate = (req_err / req_total) if req_total else 0.0

    cur_buckets = _histogram_buckets(REQUEST_LATENCY)
    base_buckets: dict[float, float] = base["latency_buckets"]
    delta_buckets = {
        le: max(0.0, cur_buckets.get(le, 0.0) - base_buckets.get(le, 0.0))
        for le in set(cur_buckets) | set(base_buckets)
    }

    def _round(v: float | None, nd: int = 3) -> float | None:
        return None if v is None else round(v, nd)

    return {
        "latency_p50_s": _round(_quantile_from_buckets(delta_buckets, 0.50)),
        "latency_p90_s": _round(_quantile_from_buckets(delta_buckets, 0.90)),
        "latency_p99_s": _round(_quantile_from_buckets(delta_buckets, 0.99)),
        "tokens_per_second": _round(tokens_per_second, 2),
        "throughput_rps": _round(throughput, 3),
        "errors_total": int(req_err),
        "error_ratio": _round(error_rate, 4),
        "requests_total": int(req_total),
        "cost_usd_per_hour": round(cost_usd_per_hour, 4),
        "inflight": _gauge_value(INFLIGHT),
        "window_s": round(elapsed, 1),
        "source": "gateway_process",
    }


def _gauge_value(gauge: Gauge) -> float:
    for family in gauge.collect():
        for sample in family.samples:
            if sample.name == gauge._name:
                return float(sample.value)
    return 0.0
