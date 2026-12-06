# §4 — Docker

```mermaid
flowchart LR
  GW[llm-gateway<br/>python:3.12-slim] --> ECR
  INF[llm-inference<br/>ollama + modelos Q4] --> ECR
  ECR --> EKS
```

| Imagen | Dockerfile | Multi-stage | User | Notas |
|--------|------------|-------------|------|-------|
| `llm-gateway` | `gateway/Dockerfile` | build → runtime | `10001` | slim · Trivy **0** HIGH/CRITICAL |
| `llm-inference` | `inference/Dockerfile` | pull → runtime | `1000` | GPU-ready; slim parcial (CUDA) |

| Requisito | Estado |
|-----------|--------|
| Multi-stage / non-root / GPU base | **Sí** |
| Secrets en imagen | **No** → Secrets Manager + ESO |
| Trivy | `make scan` · `evidence/trivy-llm-gateway_*.txt` |

```bash
make build-gateway VERSION=local && make scan
# AWS: ./deploy/aws/03-build-push.sh
```
