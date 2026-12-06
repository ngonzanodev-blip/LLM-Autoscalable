# §5 — Orquestación Kubernetes

**Cluster:** EKS `llm-prod` · ns `llm` · manifiestos `deploy/k8s/`

```mermaid
flowchart LR
  Client --> NGINX --> GW[Rollout gateway]
  GW --> INF[Rollout Ollama]
  CM[ConfigMap] --> GW
  Sec[ExternalSecret] --> GW
  HPA --> GW
  HPA --> INF
```

| Requisito | Estado | Dónde |
|-----------|--------|-------|
| Deployments | **Sí** (Argo Rollouts + canary) | `*/rollout.yaml` |
| Probes | **Sí** | `/healthz` `/readyz` · inference warmup |
| Ingress + TLS | **Sí** | NGINX · nip.io · cert-manager |
| ConfigMap / Secrets | **Sí** | CM + ESO → `LLM_API_KEYS` |
| Anti-affinity | **Sí** | inference por hostname |
| NodeSelector GPU | **Sí** base / **off** overlay CPU | `patch-inference-cpu.yaml` |
| GPU Operator | IaC listo · runtime con `ENABLE_GPU` | cuota = 0 hoy |

```bash
kubectl -n llm get pods,ingress,hpa,rollout,vpa,secret
```
