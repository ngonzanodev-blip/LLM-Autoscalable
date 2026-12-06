# §7 — Pipeline de serving

**Live en EKS.** Enunciado “vLLM” → aquí **Ollama** (§2). RAG: no.

```mermaid
sequenceDiagram
  participant C as Client
  participant I as Ingress
  participant G as Gateway
  participant O as Ollama
  C->>I: HTTPS /v1/chat/completions
  I->>G: llm-gateway-stable
  Note right of G: auth limiter router guardrails
  G->>O: :11434
  O-->>G: tokens
  G-->>C: JSON / SSE
```

| Paso | Estado | Detalle |
|------|--------|---------|
| Ingress → Gateway | **Sí** | NGINX · nip.io TLS |
| Gateway → LLM | **Sí** | `LLM_BACKEND_URL=http://llm-inference:11434` |
| Batching | **Sí** | `OLLAMA_NUM_PARALLEL=4` + `LLM_MAX_CONCURRENCY` |
| Inferencia | **Sí** (CPU) | Q4; GPU pendiente cuota |
| E2E | **Sí** | `evidence/pipeline-e2e-*.txt` |

```bash
curl -sk https://llm.3.12.10.204.nip.io/healthz
kubectl -n llm get ingress,svc,pods
```
