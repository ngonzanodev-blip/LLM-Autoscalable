# §10 — Costos (FinOps)

**Hoy (CPU):** cluster **~0.48 USD/h** · GPU **0.00** (`evidence/kpi-report-aws-cpu-*.txt`)  
**Objetivo GPU:** `g5.xlarge` A10G ≈ **1.006 USD/h**

```mermaid
flowchart LR
  Load --> HPA -->|+pods| CA[+nodo g5]
  CA --> CostUp[+1 USD/h]
  HPA -->|scale-down 600s| Save[Ahorro]
```

| Instancia | USD/h | Uso |
|-----------|-------|-----|
| `g5.xlarge` A10G | **1.006** | default GPU |
| `g6.xlarge` L4 | 0.805 | alternativa |
| `g4dn.xlarge` T4 | 0.526 | demo 1 modelo |
| `m6i` ×2 + EKS | **~0.48** | runtime actual |

| Estrategia | Estado |
|------------|--------|
| Q4 + router → small | **Sí** |
| `OLLAMA_NUM_PARALLEL=4` · pre-warm | **Sí** |
| HPA scale-down lento · CA | **Sí** |
| Spot GPU | cableado (`GPU_SPOT`); off sin cuota |

Fórmulas en `prometheusrule.yaml` (`llm:cluster_cost_usd_per_hour`, `llm:gpu_nodes_cost_usd_per_hour`).
