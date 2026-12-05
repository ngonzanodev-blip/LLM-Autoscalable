"""Métricas Prometheus.

`llm_inflight_requests` es la señal principal de autoscaling: prometheus-adapter la
expone a la API custom.metrics.k8s.io y el HPA escala gateway e inference con ella.

KPIs (ver deploy/k8s/base/observability/prometheusrule.yaml):
  - Tokens/s servidos      <- llm_tokens_total{type="completion"} y llm_generation_tokens_per_second
  - Latencia P50/P90/P99   <- llm_request_duration_seconds / llm_time_to_first_token_seconds
  - Throughput (req/s)     <- llm_requests_total
"""

from prometheus_client import Counter, Gauge, Histogram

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
