# Arquitectura — LLM Autoscalable

## 1. Vista general

```
                    ┌──────────────────────────── Kubernetes ─────────────────────────────┐
 Cliente            │                                                                      │
 (OpenAI SDK,  ──►  │  Ingress NGINX ──► Service stable ─┐                                 │
  LangChain,        │  (TLS, rate-limit,                 ├─► llm-gateway pods (CPU)        │
  curl)             │   split canary %) ─► Service canary┘    FastAPI · 1 worker/pod       │
                    │                                         auth · backpressure · métricas│
                    │                                              │                       │
                    │                                              ▼ Service llm-inference │
                    │                                   llm-inference pods (GPU NVIDIA)    │
                    │                                   Ollama + modelo en la imagen       │
                    │                                   1 GPU/pod · 1 pod/nodo             │
                    │                                                                      │
                    │  Prometheus ◄── /metrics gateway  ◄── DCGM exporter (GPU Operator)   │
                    │      │                                                               │
                    │      ├─► prometheus-adapter ─► HPA (gateway + inference)             │
                    │      └─► Argo Rollouts AnalysisTemplate ─► promoción / rollback      │
                    │  VPA recommender ─► requests de CPU/mem                              │
                    │  Cluster Autoscaler / Karpenter ─► nodos GPU nuevos                  │
                    └──────────────────────────────────────────────────────────────────────┘
```

**Dos niveles desacoplados** que escalan de forma independiente:

| Nivel | Responsabilidad | Recurso escaso | Escala por |
|---|---|---|---|
| `llm-gateway` | API, auth, validación, límites, métricas, streaming | CPU | peticiones en curso por pod |
| `llm-inference` | Ejecutar el modelo | GPU (VRAM) | % uso de GPU **y** cola total de peticiones |

Separarlos evita pagar GPU por trabajo de CPU (TLS, JSON, auth) y permite cambiar el
motor de inferencia (Ollama → vLLM) sin tocar la API.

## 2. Gateway (Python) — Clean / Hexagonal

```
gateway/app/
├── main.py              Composition root (crea la app, inyecta dependencias)
├── api/                 Capa HTTP (adaptador de entrada)
│   ├── routes/chat.py   /v1/chat/completions, /v1/models  (OpenAI-compatible)
│   ├── routes/health.py /healthz (liveness), /readyz (readiness)
│   ├── deps.py          DI + autenticación Bearer
│   ├── errors.py        Excepciones de dominio → HTTP (formato error OpenAI)
│   └── middleware.py    request-id, access log JSON, métricas HTTP
├── services/            Casos de uso (no conoce HTTP ni Ollama)
├── domain.py            Entidades: Message, ChatQuery, ChatResult, StreamChunk
├── backends/            Adaptadores de salida (puerto LLMBackend)
│   ├── ollama.py        Ollama /api/chat
│   ├── openai_compat.py vLLM / TGI / llama.cpp server
│   └── factory.py
└── core/                config (12-factor), logging, metrics, limiter
```

Decisiones clave:

- **API OpenAI-compatible**: cualquier SDK/framework existente funciona cambiando `base_url`.
- **Ports & Adapters**: `LLM_BACKEND=openai` + `LLM_BACKEND_URL=http://vllm:8000` migra a vLLM.
- **Backpressure**: semáforo por pod; si no hay slot en 2 s responde `429 + Retry-After`.
  Evita colas infinitas y timeouts en cascada mientras el HPA agrega capacidad.
- **1 worker uvicorn por pod**: el escalado lo hace Kubernetes; métricas y límites por pod son exactos.
- **Liveness ≠ readiness**: liveness no depende de la GPU (evita reinicios en cascada);
  readiness sí (saca el pod del balanceo si el backend no responde).
- **Graceful shutdown**: `preStop sleep` + `--timeout-graceful-shutdown` dejan terminar los streams.
- **Métricas**: `llm_inflight_requests`, `llm_requests_total`, `llm_request_duration_seconds`,
  `llm_time_to_first_token_seconds`, `llm_tokens_total`, `llm_rejected_requests_total`.

## 3. Autoscaling

### HPA (Horizontal Pod Autoscaler)
- **Gateway**: métrica `llm_inflight_requests` (Pods) objetivo 20 por pod (≈60% de `MAX_CONCURRENCY=32`).
  Sube rápido (×2 cada 30 s) y baja despacio (ventana 5 min).
- **Inference**: el máximo de dos señales:
  - `gpu_utilization` (DCGM_FI_DEV_GPU_UTIL) objetivo 70%.
  - `llm_gateway_inflight_total` (External) objetivo 4 por réplica = `OLLAMA_NUM_PARALLEL`.
  Baja muy despacio (10 min, 1 pod cada 5 min): arrancar una réplica GPU lleva minutos.
- Cuando el HPA crea pods GPU que no caben, **Cluster Autoscaler/Karpenter** añade nodos GPU.

### VPA (Vertical Pod Autoscaler)
- **Gateway** `updateMode: Recreate`: ajusta CPU/memoria al uso real.
  No hay conflicto con el HPA porque este **no** usa CPU/memoria (regla: nunca HPA y VPA sobre el mismo recurso).
- **Inference** `updateMode: Off`: solo recomienda. Expulsar un pod GPU = recargar el modelo en VRAM.
  Las recomendaciones se aplican de forma controlada vía canary.

### NVIDIA GPU Operator
Driver, container toolkit, device plugin (`nvidia.com/gpu`), GPU Feature Discovery
(`nvidia.com/gpu.present`) y DCGM exporter (métricas de GPU para el HPA).
Opcional: MIG o time-slicing para compartir una GPU entre réplicas de modelos pequeños.

### Pod Anti-Affinity
- **Inference**: `required` por `kubernetes.io/hostname` → 1 réplica por nodo GPU.
  Una caída de nodo solo tumba una réplica. (Con nodos multi-GPU cambiar a `preferred`.)
- **Gateway**: `preferred` (no bloquea el scale-out) + `topologySpreadConstraints` por zona.
- **PDB** `maxUnavailable: 1` en ambos para drenados y actualizaciones del VPA.

### Canary Deployments (Argo Rollouts)
- **Gateway**: división real de tráfico en NGINX 10% → 25% → 50% → 100%, con análisis continuo.
- **Inference**: canary por proporción de réplicas (cambio de modelo = nuevo tag de imagen).
- **AnalysisTemplate** (`llm-canary-health`): éxito ≥ 99%, p95 latencia < 30 s, p95 TTFT < 5 s.
  Comparación por `rollouts_pod_template_hash` (solo pods canary). Si falla → **rollback automático**.

## 4. Seguridad
- Auth por API key (Bearer, comparación en tiempo constante); keys vía External Secrets.
- Ollama no tiene auth → `NetworkPolicy`: solo el gateway llega a `llm-inference`.
- Contenedores no-root, `seccomp: RuntimeDefault`, sin capabilities, rootfs read-only (gateway).
- Rate limit por IP en el Ingress; límite de `max_tokens` en el gateway; `/docs` deshabilitado en prod.
- Pod Security Standards en el namespace.

## 5. Imagen de inferencia
El modelo se **incluye en la imagen** (`inference/Dockerfile`):
scale-up sin descargar GBs, versiones inmutables y canary de modelos por tag.
El `startupProbe` (`warmup.sh`) carga el modelo en VRAM antes de marcar el pod Ready,
así el tráfico nunca llega a réplicas frías.

## 6. Evolución recomendada
- **vLLM** para máximo throughput en GPU (continuous batching, PagedAttention); ya soportado por el adapter `openai`.
- **KEDA** si se quiere scale-to-zero de GPUs fuera de horario.
- **OpenTelemetry tracing** gateway → inference.
- Caché semántica / de prompts delante del gateway.
