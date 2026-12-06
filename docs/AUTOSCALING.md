# Estrategias de autoscaling

```mermaid
flowchart TB
  Inflight[llm_inflight / cola] --> HPA_G[HPA gateway]
  GPUUtil[gpu_utilization DCGM] --> HPA_I[HPA inference]
  Cola[inflight total] --> HPA_I
  HPA_I -->|Pending nvidia.com/gpu| CA[Cluster Autoscaler]
  CA --> Node[Nodo g5]
  VPA_G[VPA gateway Recreate] --> GW[Pods gateway]
  VPA_I[VPA inference Off] -.-> Inf[Pods inference]
```

| Capa | Estrategia | Detalle |
|------|------------|---------|
| Pods gateway | HPA | Target ~60% de `LLM_MAX_CONCURRENCY` (métrica inflight) |
| Pods inference | HPA | Dual: `gpu_utilization` 70% **o** cola (= `OLLAMA_NUM_PARALLEL`); sin GPU solo cola |
| Nodos | Cluster Autoscaler | ASG CPU/GPU; balance-similar-node-groups |
| Vertical gateway | VPA Recreate | Ajusta CPU/mem requests |
| Vertical inference | VPA **Off** | Evita recreate con modelo en VRAM |
| Canary | Argo Rollouts | Análisis Prometheus antes de 100% |
| Scale-down inference | 600 s | Cold-start caro |

Config: `deploy/k8s/base/gateway/hpa.yaml`, `inference/hpa.yaml`, `02-install-platform.sh` (CA).  
Contexto GPU: [GPU.md](GPU.md) · costos: [COST.md](COST.md).
