# §8 — GPU serving

**Diseño:** `g5.xlarge` **A10G** · Operator + DCGM · HPA `gpu_utilization` 70% · CA  
**Runtime:** cuota G/VT OD **= 0** (y Spot = 0) → CPU only · `ENABLE_GPU=false`

```mermaid
flowchart TB
  HPA[HPA inference] -->|util 70% / cola| Pending
  Pending --> CA[Cluster Autoscaler]
  CA --> Node[g5 A10G + taint]
  Node --> DCGM
  DCGM --> Prom[Prometheus]
  Prom --> HPA
```

| Requisito | Estado |
|-----------|--------|
| CA / HPA GPU / precios | **Sí** (cableado) |
| DCGM / Operator live | **No** (sin cuota) |
| 1 GPU/pod · taint · nodeSelector | **Sí** en base YAML |
| Costo GPU $/h | fórmula OK · medido **0.00** hoy |

**Activar:** cuota > 0 → `ENABLE_GPU=true` → `01` / `02` / `04` → quitar overlay CPU.

```bash
kubectl get nodes -L node.kubernetes.io/instance-type
# tras GPU: kubectl -n gpu-operator get pods
```

Detalle issues: [`ISSUES.md`](ISSUES.md) · autoscaling: [`AUTOSCALING.md`](AUTOSCALING.md)
