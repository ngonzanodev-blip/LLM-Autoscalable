# §6 — Arquitectura Kubernetes (LLM Gateway)

**EKS** `llm-prod` · sin mesh · sin RAG · GPU diseñada (`ENABLE_GPU`), runtime CPU (cuota = 0)

```mermaid
flowchart TB
  Users[Clientes] -->|HTTPS| NINX[NGINX + TLS]
  NINX --> GW[Gateway FastAPI]
  GW --> INF[Ollama]
  subgraph Plataforma
    PROM[Prometheus]
    ARGO[Argo Rollouts]
    ESO[External Secrets]
    HPA[HPA / VPA]
  end
  HPA --> GW
  HPA --> INF
  ESO --> GW
  subgraph GPU["GPU — pendiente cuota"]
    g5[g5 A10G]
    GPO[GPU Operator + DCGM]
  end
  INF -.-> g5
```

```mermaid
flowchart LR
  CI[kubectl / CI] --> EKS[EKS API]
  Net[Internet] --> ELB --> Ing[Ingress] --> GW[Gateway] --> Oll[Ollama]
  EKS --> HPA
  HPA --> GW
  HPA --> Oll
```

| Pieza | Estado |
|-------|--------|
| Ingress / HPA / VPA / Metrics Server | **Sí** |
| API GW ext (NGINX) + int (FastAPI) | **Sí** |
| GPU pool + Operator | **Parcial** (IaC; 0 nodos) |
| Service mesh / Vector DB | **N/A** (omitidos) |

Manifiestos: `deploy/k8s/` · plataforma: `02-install-platform.sh`
