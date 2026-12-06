# §1 — Caso de uso

**Producto:** API LLM open-source autoscalable (**LLM Gateway** en EKS).  
**URL:** https://llm.3.12.10.204.nip.io · UI local: http://localhost:8000/

```mermaid
flowchart LR
  User[Usuario / SDK OpenAI] --> API[Gateway FastAPI]
  API --> Models[Llama / Gemma / Mistral / Qwen]
  API --> Scale[HPA + Canary]
  API --> KPIs[P50/P90/P99 · tok/s · rps · $/h]
```

## Problema

Servir modelos **open-source** con **carga variable**, sin atarse a un SaaS cerrado, con métricas y costo visibles.

## Solución desarrollada

| Qué | Cómo |
|-----|------|
| API | OpenAI-compatible: `/v1/chat/completions`, `/v1/models` |
| Modelos | Llama 3.2 · Gemma 3 · Mistral · Qwen 2.5 (Q4 / Ollama) |
| Runtime | EKS `llm-prod` · ns `llm` · Ingress TLS nip.io |
| Carga variable | HPA gateway+inference · VPA gateway · anti-affinity · Argo canary |
| GPU autoscaling | Diseñado (g5 + Operator); **runtime CPU** (cuota GPU = 0) |
| UX | Chat web + KPIs en header (`/ui/kpis`) |

## KPIs (obligatorios)

| KPI | Dónde se ve | Medido hoy (CPU) |
|-----|-------------|------------------|
| Tokens/s por pod | Prometheus / Grafana / UI | ~0.2 tok/s/pod (evidence KPI) |
| Latencia P50 / P90 / P99 | Idem + loadtest | ~24 / 54 / 67 s (CPU; sube con GPU) |
| Throughput req/s | Idem | loadtest + recording rules |
| Costo $/h | Grafana + UI + rules | cluster **~0.48** · GPU **0.00** |
| GPU utilization | DCGM (cuando haya cuota) | vacío hasta Operator |

Evidence: `docs/evidence/kpi-report-aws-cpu-*.txt` · `loadtest-aws-cpu-*.json`

## Fuera de alcance (a propósito)

RAG / vector DB · service mesh · vLLM (upgrade futuro GPU).
