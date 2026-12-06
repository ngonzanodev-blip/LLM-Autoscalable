# Guía de exposición (corta)

Tabla [`project.md`](../project.md) · arquitectura **LLM Gateway** (Ingress → FastAPI → Ollama).

| # | Pts | Di (corto) | Muestra |
|---|-----|------------|---------|
| 1 | 10 | API open-source + KPIs + carga variable en EKS | [USE_CASE.md](USE_CASE.md) · UI |
| 2 | 10 | Llama 3.2 Q4 + Ollama + EKS | [MODEL.md](MODEL.md) |
| 3 | 10 | Router + Guardrails + Context | [PATTERNS.md](PATTERNS.md) |
| 4 | 8 | Multi-stage · Trivy 0 · secrets out | [DOCKER.md](DOCKER.md) |
| 5 | 8 | Rollouts · probes · Ingress · HPA | `kubectl -n llm get …` |
| 6 | 10 | Capas LLM Gateway | [ARCHITECTURE.md](ARCHITECTURE.md) |
| 7 | 10 | Request→GW→Ollama | [PIPELINE.md](PIPELINE.md) |
| 8 | 6 | GPU diseñada; cuota = 0 | [GPU.md](GPU.md) · [ISSUES.md](ISSUES.md) |
| 9 | 6 | CodeBuild→ECR→canary→tests | [CICD.md](CICD.md) |
| 10 | 7 | ~0.48 USD/h CPU · FinOps | [COST.md](COST.md) |
| 11 | 7 | Grafana LLM KPIs | [OBSERVABILITY.md](OBSERVABILITY.md) |
| 12 | 8 | Índice docs | [README.md](README.md) |

**Cierre:** gap runtime = GPU por cuota AWS.
