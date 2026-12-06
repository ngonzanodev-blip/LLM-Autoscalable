# §2 — Modelo + infraestructura

**Decisión:** Llama 3.2 (`llama3.2`) · **Q4** · **Ollama** · **EKS** `us-east-2` (`llm-prod`)

Secundarios: `gemma3:4b`, `mistral`, `qwen2.5:7b`

```mermaid
flowchart LR
  API[Gateway OpenAI] --> Oll[Ollama Q4]
  Oll --> S[llama3.2 principal]
  Oll --> Sec[Gemma / Mistral / Qwen]
  Oll --> EKS[EKS us-east-2]
```

| Tema | Elegido | Por qué |
|------|---------|---------|
| Modelo | Llama 3.2 ~3B | Cabe en CPU hoy y en 1× A10G; latencia OK |
| Quant | Q4 GGUF | ~**3–5 GB**; más tok/s que FP16 |
| Servidor | Ollama | Q4 nativo + multi-modelo; vLLM = upgrade GPU |
| Cloud | EKS | Ya provisionado (ECR, SM, HPA, Prometheus) |
| No principal | 70B / MoE | VRAM/RAM fuera de alcance |

| Entorno | Throughput (orden) | Evidencia |
|----------|-------------------|-----------|
| CPU EKS hoy | bajo (~tok/s puntuales) | `evidence/kpi-report-aws-cpu-*.txt` |
| GPU A10G (objetivo) | decenas tok/s/réplica | tras `ENABLE_GPU=true` |

**GPU:** node group `g5` diseñado; runtime CPU (cuota G/VT = 0).
