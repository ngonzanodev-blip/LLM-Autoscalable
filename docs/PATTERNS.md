# §3 — Patrones LLM

**Aplicados:** Inference Router · Guardrail · Efficient Context  
**Omitidos:** Speculative · MoE serving · batching vLLM (stack = Ollama)

```mermaid
flowchart LR
  C[Client] --> G[Gateway]
  G --> R{Router auto?}
  R -->|short| S[llama3.2]
  R -->|long| L[qwen2.5:7b]
  G --> GR[Guardrails]
  G --> Cap[max_tokens / max_prompt]
  S --> O[Ollama]
  L --> O
```

| Patrón | Qué hace | Código | Trade-off |
|--------|----------|--------|-----------|
| **Router** | `model=auto` → small/large | `llm_service.resolve_model` | Heurística chars/tokens |
| **Guardrail** | Block input + redact output | `guardrails.py` | Regex ≠ ML |
| **Context** | Caps tokens/prompt | `max_tokens_limit` · `max_prompt_chars` | Corta casos muy largos |

**Tests:** `test_router.py` · `test_guardrails.py`  
**Nota:** redeploy imagen gateway para nip.io si ECR va atrasado.
