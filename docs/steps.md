# Steps — avance del proyecto

Última actualización: **2026-12-05 22:45 (UTC-5)**  
Fuente: [`project.md`](../project.md) · Cloud: **EKS (AWS)** `us-east-2`

**Cómo se usa este archivo**

- Al terminar de implementar un paso de `project.md`, se agrega aquí qué se hizo.
- Si hay **elección** (p. ej. qué modelo de la lista), el agente **pregunta primero** y espera respuesta.
- Columnas estándar: `# | Requisito | ¿Se hizo? | Evidencia | Observación / por qué`

---

## Estado global (revisión 2026-12-05 22:45)

Verificado en runtime EKS: pods gateway×3 + inference×2 Running · Ingress nip.io · HPA/Rollouts OK · nodos solo `m6i` · **sin** ns `gpu-operator` · `/healthz` OK.

| Resultado | Qué |
|-----------|-----|
| **Desarrollado (Sí)** | API 4 familias · Ollama Q4 · EKS · Docker/Trivy · Rollouts/probes/Ingress/Secrets/HPA/VPA/canary · pipeline E2E · CI/CD · costos · Grafana/alertas · docs §12 · UI local KPIs · patrones en código |
| **Parcial (diseño OK, runtime limitado)** | GPU autoscaling · GPU Operator · DCGM/util · NodeSelector GPU · Spot · HPA por `gpu_utilization` · paneles GPU · costo $/h GPU (=0) |
| **Pendiente operativo** | Redeploy gateway a ECR/nip.io (`/ui/config`, `/ui/kpis`, router/guardrails en prod → hoy `Not Found`) |
| **N/A a propósito** | Service mesh · RAG · Speculative · MoE · vLLM continuous batching |

**Veredicto:** el proyecto está **desarrollado** para la rúbrica salvo el bloqueo de **cuota GPU AWS** y el **redeploy** de la imagen gateway con UI/patrones nuevos. No falta diseño mayor.

Autoevaluación: [`EVALUATION.md`](EVALUATION.md) · Caso de uso: [`USE_CASE.md`](USE_CASE.md)

---

## Paso 1 — Definición avanzada del caso de uso

### 1.1 API LLM con modelos open-source

**Elección de modelos (preguntar antes de cambiar):** Llama 3 · Gemma · Mistral · Qwen  
**Decisión tomada:** se implementaron **las cuatro familias** (no un solo modelo).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 1.0 | Documento caso de uso | **Sí** | [`USE_CASE.md`](USE_CASE.md) | Problema, solución, KPIs, diagrama. |
| 1.1 | Implementar API LLM open-source | **Sí** | FastAPI OpenAI-compatible `/v1/chat/completions`, `/v1/models` · https://llm.3.12.10.204.nip.io | Gateway + Ollama en EKS (CPU). |
| 1.1.a | Llama 3 | **Sí** | Tag `llama3.2` en imagen `llm-inference:multi-v1` | Familia Llama 3 (3B Q4). |
| 1.1.b | Gemma | **Sí** | Tag `gemma3:4b` | Familia Gemma. |
| 1.1.c | Mistral | **Sí** | Tag `mistral` | Familia Mistral 7B. |
| 1.1.d | Qwen | **Sí** | Tag `qwen2.5:7b` | Familia Qwen 2.5. |

### 1.2 Servir en Kubernetes con GPU autoscaling

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 1.2 | Servir el modelo en Kubernetes con GPU autoscaling | **Parcial** | EKS `llm-prod` · pods inference Running · manifiestos GPU listos | **Sí** en Kubernetes (CPU). **No** autoscaling GPU en runtime: cuota *Running On-Demand G and VT* = **0** (solicitud 8 vCPU en `CASE_OPENED`). `ENABLE_GPU=false`. |

### 1.3 Carga variable (mecanismos)

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 1.3.a | Horizontal Pod Autoscaler (HPA) | **Parcial** | HPA `llm-gateway` + `llm-inference` activos en ns `llm` | Gateway por `llm_inflight`. Inference en CPU escala por cola; **no** por `gpu_utilization` (sin DCGM). |
| 1.3.b | Vertical Pod Autoscaler (VPA) | **Sí** | VPA gateway `Recreate` · inference `Off` | Inference en Off a propósito (evitar recreate con modelo en memoria/VRAM). |
| 1.3.c | NVIDIA GPU Operator | **No** (runtime) | Helm values + script `02` listos | Omitido porque `ENABLE_GPU=false` mientras no hay cuota GPU / node group `g5`. |
| 1.3.d | Pod Anti-Affinity | **Sí** | Rollout inference `required` por hostname | Desplegado y activo en el cluster. |
| 1.3.e | Canary Deployments | **Sí** | Argo Rollouts gateway + inference **Healthy** | AnalysisTemplate con `count`; canary operativo. |

### 1.4 KPI obligatorios

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 1.4.a | Tokens/s servidos por pod | **Sí** (CPU) | `docs/evidence/kpi-report-aws-cpu-20261205-1749.txt` → **0.2 tok/s/pod** · loadtest **3.8 tok/s** total | Cableado en Prometheus + medido bajo carga. Valor bajo por Ollama en CPU. |
| 1.4.b | Latencia P50, P90, P99 | **Sí** (CPU) | Loadtest: **24.4 / 53.8 / 67.1 s** · `loadtest-aws-cpu-20261205-1745.json` | Medido. Latencia alta esperable sin GPU. |
| 1.4.c | GPU Utilization | **No** | Prometheus: `sin datos` | Sin GPU Operator / DCGM / nodos GPU. |
| 1.4.d | Throughput (req/s) | **Sí** (CPU) | Loadtest: **0.063 req/s** (15/15 ok, 0×429) | Medido con carga variable 1→2→4→1. |
| 1.4.e | Costo estimado $/h (GPU nodes) | **No** (GPU) / **Sí** (cluster CPU) | GPU **0.00 USD/h** · cluster CPU **0.48 USD/h** | Fórmula Prometheus lista; nodos GPU = 0 por cuota. |

---

## Paso 2 — Selección del modelo + infraestructura

**Decisiones del usuario:** Llama (**A**, ya instalado) · **Q4** · servidor a recomendar · **EKS**.  
**Recomendación aplicada:** **Ollama** (nativo Q4/GGUF, ya en EKS CPU; vLLM/TGI cuando haya GPU y se priorice throughput).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 2.a | Elegir modelo | **Sí** | `llama3.2` (Llama 3 small) · [`docs/MODEL.md`](MODEL.md) | Principal; Gemma/Mistral/Qwen quedan secundarios. |
| 2.b | Justificar VRAM | **Sí** | MODEL.md §2 | Q4 ~3–5 GB total orientativo; cabe en 1× A10G (`g5.xlarge`). |
| 2.c | Quantization | **Sí** | Q4 (GGUF / Ollama) | Elegido por usuario; trade-off memoria vs calidad. |
| 2.d | Throughput esperado | **Sí** | MODEL.md §4 + KPIs CPU | CPU medido ~0.2 tok/s/pod; GPU estimado (pendiente cuota). |
| 2.e | Parámetros servidor | **Sí** | Ollama + gateway FastAPI | Descarta vLLM/TGI/SGLang por ahora (ver MODEL.md §3). |
| 2.f | Cloud | **Sí** | EKS `llm-prod` `us-east-2` | Confirmado; AKS/GKE no. |
| 2.g | Cambiar despliegue | **N/A** | Runtime ya = Llama + Q4 + Ollama + EKS | Sin redeploy: la decisión coincide con lo desplegado. |

---

## Paso 3 — Patrones de diseño LLM

**Recomendación aplicada (sin espera):** Inference Router + Guardrail + Efficient Context.  
Omitidos: Speculative Decoding, MoE Serving, Batching vLLM (no encajan con Ollama/Q4/§2).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 3.a | Seleccionar patrón(es) | **Sí** | [`docs/PATTERNS.md`](PATTERNS.md) | Tres patrones documentados y justificados. |
| 3.b | Inference Router | **Sí** (código) / **Parcial** (EKS) | `llm_service.resolve_model` · `tests/test_router.py` | Código+tests OK; nip.io sin `/ui/*` hasta redeploy. |
| 3.c | Guardrail (Shielding) | **Sí** (código) / **Parcial** (EKS) | `guardrails.py` · `tests/test_guardrails.py` | En repo; **no** en imagen nip.io actual. |
| 3.d | Efficient Context | **Sí** | `max_tokens_limit` + `max_prompt_chars` | Caps en gateway. |
| 3.e | Diagramas | **Sí** | PATTERNS.md (Mermaid) | |
| 3.f | Trade-offs + latencia/costo/throughput + K8s | **Sí** | PATTERNS.md §§1–3 | |
| 3.g | Speculative / MoE / vLLM batching | **N/A** | — | Fuera de alcance con stack actual. |

---

## Paso 4 — Contenerización con Docker

**Recomendación:** FastAPI slim + Ollama GPU-ready (no vLLM/TGI). Stack ya construido; documentado en [`docs/DOCKER.md`](DOCKER.md).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 4.a | Imagen servidor LLM | **Sí** | `inference/Dockerfile` · ECR `llm-inference:multi-v1` | Ollama (decisión §2), no vLLM/TGI/SGLang. |
| 4.b | Imagen API Gateway | **Sí** | `gateway/Dockerfile` · ECR `llm-gateway:1.0.0` | FastAPI / uvicorn. |
| 4.c | Multi-stage build | **Sí** | Ambos Dockerfiles (`build`/`pull` → runtime) | |
| 4.d | Imagen slim | **Sí** / **Parcial** | gateway `python:3.12-slim` | Inference usa base Ollama completa (GPU); slim rompería CUDA. |
| 4.e | Non-root user | **Sí** | `USER 10001` / `USER 1000` | |
| 4.f | GPU-enabled base | **Sí** | `ollama/ollama` | Lista para `g5` cuando haya cuota. |
| 4.g | Variables en Secrets | **Sí** | ExternalSecret → `LLM_API_KEYS` · SM `llm-gateway/api-keys` | No bakeadas en imagen. |
| 4.h | Trivy | **Sí** | `make scan` · `docs/evidence/trivy-llm-gateway_local-20261205-1808.txt` | Gateway **0** HIGH/CRITICAL unfixed. |

---

## Paso 5 — Orquestación Kubernetes (EKS)

**Recomendación:** EKS + Argo Rollouts + NGINX Ingress (ya desplegado). Detalle: [`docs/K8S.md`](K8S.md).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 5.a | Deployments | **Sí** | Rollouts `llm-gateway` (3) + `llm-inference` (2) Available | Rollout ⊇ Deployment + canary. |
| 5.b | GPU-enabled Pods | **Parcial** | Base: `nvidia.com/gpu: 1` · runtime: overlay CPU | Manifiesto listo; sin nodos GPU (cuota 0). |
| 5.c | NodeSelector / GPU labels | **Parcial** | Base `nvidia.com/gpu.present` · removido en overlay eks | Activo solo con `ENABLE_GPU`. |
| 5.d | Pod Anti-Affinity | **Sí** | Inference `required` hostname | Verificado en manifiesto + diseño HA. |
| 5.e | ConfigMaps + Secrets | **Sí** | CM `llm-gateway-config` · Secret `llm-gateway-secrets` + TLS | Live en ns `llm`. |
| 5.f | Liveness / Readiness | **Sí** | Gateway `/healthz` `/readyz` · Inference `/` `/api/tags` | + startupProbe warmup. |
| 5.g | Ingress NGINX | **Sí** | `ingressClassName: nginx` · `llm.3.12.10.204.nip.io` | TLS + canary Ingress presentes. |

---

## Paso 6 — Arquitectura completa en Kubernetes

**Recomendación:** sin Service Mesh ni Vector DB (opcionales). Diagramas Mermaid en [`docs/ARCHITECTURE.md`](ARCHITECTURE.md).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 6.a | GPU Node Pool | **Parcial** | `01-setup-aws.sh` nodegroup `g5` | Definido; 0 nodos GPU (cuota). Nodos actuales: m6i.xlarge. |
| 6.b | NVIDIA GPU Operator | **Parcial** | script `02` + values EKS | No instalado: `ENABLE_GPU=false`. |
| 6.c | HPA + VPA | **Sí** | HPA×2 · VPA gateway Recreate / inference Off | Live ns `llm`. |
| 6.d | Metrics Server | **Sí** | `kube-system/metrics-server` Running | |
| 6.e | Ingress Controller | **Sí** | ingress-nginx Running | |
| 6.f | Service Mesh | **N/A** | — | Opcional; no Istio/Linkerd. |
| 6.g | API Gateway int/ext | **Sí** | NGINX externo + FastAPI interno | |
| 6.h | Vector DB RAG | **N/A** | — | Opcional; sin RAG. |
| 6.i | Mermaid / PlantUML | **Sí** | ARCHITECTURE.md | |

---

## Paso 7 — Pipeline de serving

**Recomendación:** pipeline Ingress → Gateway → **Ollama** (no vLLM); batching = `OLLAMA_NUM_PARALLEL`. Detalle: [`docs/PIPELINE.md`](PIPELINE.md).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 7.a | Pipeline Request→…→Client | **Sí** | Live: 3 gw + 2 inf · smoke `Hola, ¿cómo?` · `docs/evidence/pipeline-e2e-20261205-1840.txt` | Implementado en EKS (Ollama, no vLLM). |
| 7.b | Continuous batching | **Parcial** | `OLLAMA_NUM_PARALLEL=4` | Análogo Ollama; no continuous batching vLLM. |
| 7.c | GPU Inference | **Parcial** | Manifiesto GPU + runtime CPU | Cuota GPU = 0. |
| 7.d | RAG opcional | **N/A** | — | Sin Vector DB. |
| 7.e | Exp. batch size | **Parcial** | Loadtest stages 1/2/4 + knobs documentados | Sweep `NUM_PARALLEL` formal → con GPU. |
| 7.f | Exp. max concurrency | **Sí** (CPU) | loadtest 0×429 · limiter 32 · parallel 4 | |
| 7.g | Exp. GPU mem fragmentation | **No** | — | Requiere DCGM/GPU. |
| 7.h | Speculative decoding | **N/A** | — | No aplica (Ollama / §3). |

---

## Paso 8 — Infraestructura de serving con GPU

**Recomendación:** nodos **A10G** (`g5.xlarge`) · CA + DCGM + taints. Buenas prácticas en [`docs/GPU.md`](GPU.md).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 8.a | Cluster Autoscaler | **Sí** | Deploy CA en `kube-system` · Pod Identity | Sin ASG GPU aún (cuota 0). |
| 8.b | DCGM metrics | **Parcial** | Operator values + PrometheusRule + adapter | Config lista; Operator no instalado. |
| 8.c | Nodos A10G/L4/L40S/T4 | **Sí** (evaluación) | GPU.md §3 · precios + `g4dn` en PrometheusRule | Default **A10G** `g5.xlarge`. |
| 8.d | GPU utilization | **Parcial** | HPA target 70% · records DCGM | Sin series en runtime. |
| 8.e | Power consumption | **Parcial** | `llm:gpu_power_watts:*` (PrometheusRule) | Si aplica / cuando DCGM exporte power. |
| 8.f | Costo por throughput | **Sí** (fórmulas) | `llm:gpu_nodes_cost_*` · cost/1M tokens | GPU $/h = 0 sin nodos. |
| 8.g | Buenas prácticas | **Sí** | GPU.md §2 (taint, anti-affinity, CA, scale policies, non-root, cuota gate…) | |

---

## Paso 9 — CI/CD completo

**Recomendación:** CodeBuild → ECR → Kustomize + Argo Rollouts → health → `loadtest.py` / k6. Doc: [`docs/CICD.md`](CICD.md).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 9.a | Build Dockerfile | **Sí** | `03-build-push.sh` + CodeBuild buildspec | gateway + inference |
| 9.b | Push ECR | **Sí** | Repos ECR + tags inmutables | |
| 9.c | Aplicar Helm | **Sí** (plataforma) | `02-install-platform.sh` Helm charts | App = **Kustomize** (`04-deploy.sh`), no chart de app |
| 9.d | Canary Argo Rollouts | **Sí** | Rollouts + AnalysisTemplate + Ingress canary | Live Healthy |
| 9.e | Health checks | **Sí** | Probes + gate en `04-deploy.sh` (`/healthz` `/readyz`) | |
| 9.f | Tests de carga | **Sí** | `scripts/loadtest.py` · `scripts/k6-smoke.js` · evidence JSON | Locust no; K6 + loadtest Python |
| 9.g | Orquestación CI | **Sí** | `scripts/ci-pipeline.sh` · `make cicd` / `loadtest` / `k6` | |

---

## Paso 10 — Optimización de costos

Detalle: [`docs/COST.md`](COST.md).

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 10.a | Costo nodo GPU $/h | **Sí** | PrometheusRule precios g5/g6/g6e/g4dn · `llm:gpu_nodes_cost_usd_per_hour` | g5.xlarge ≈ **1.006 USD/h** |
| 10.b | Impacto autoscaling | **Sí** | COST.md §2 · HPA 600s down · CA | Medido cluster CPU 0.48 USD/h |
| 10.c | Small vs large | **Sí** | Router + comparación COST.md | |
| 10.d | Q4 vs FP16 | **Sí** | Q4 elegido §2 · tabla COST | |
| 10.e | Batch chico vs grande | **Sí** | NUM_PARALLEL + loadtest stages | |
| 10.f | Spot nodes | **Parcial** | `GPU_SPOT` en config + `01-setup-aws.sh` | Listo; no activo (sin GPU) |
| 10.g | Pre-warmed pods | **Sí** | warmup.sh · KEEP_ALIVE=-1 | |
| 10.h | Aggressive batching | **Sí** | PARALLEL=4 · MAX_QUEUE=64 | |
| 10.i | Small p/ requests simples | **Sí** | Inference Router `model=auto` | Redeploy gateway para nip.io |

---

## Paso 11 — Observabilidad y métricas

Detalle: [`docs/OBSERVABILITY.md`](OBSERVABILITY.md). Rules aplicadas live en ns `llm`.

| # | Requisito | ¿Se hizo? | Evidencia | Observación / por qué |
|---|-----------|-----------|-----------|------------------------|
| 11.a | Prometheus GPU DCGM | **Parcial** | records `llm:gpu_*` | Sin series hasta GPU Operator |
| 11.b | CPU / memory | **Sí** | `llm:pod_cpu_cores` · `llm:pod_memory_bytes` | |
| 11.c | Pod restart count | **Sí** | `llm:pod_restarts_*` + alerta | |
| 11.d | Latencia API | **Sí** | P50/P90/P99 + TTFT | |
| 11.e | Grafana P50/P90/P99 | **Sí** | CM `llm-kpis-dashboard` | Grafana Running |
| 11.f | Grafana GPU / tok/s / req/s / errors | **Sí** | Dashboard LLM KPIs · `llm:errors_per_second` | GPU panels vacíos sin DCGM |
| 11.g | Alerta GPU throttling | **Sí** | `LLMGPUThrottling` | |
| 11.h | Alerta latencia > 800 ms | **Sí** | `LLMLatencyOver800ms` | severity info (CPU dispara) |
| 11.i | Alerta reinicios repetidos | **Sí** | `LLMPodRepeatedRestarts` | |

---

## Paso 12 — Documentación final

**Índice:** [`docs/README.md`](README.md) · README raíz del repo.

| # | Entregable | ¿Se hizo? | Evidencia |
|---|------------|-----------|-----------|
| 12.0 | Caso de uso | **Sí** | [USE_CASE.md](USE_CASE.md) |
| 12.a | Guía de Usuario | **Sí** | [USER_GUIDE.md](USER_GUIDE.md) · KPIs + Grafana |
| 12.b | Guía de Administrador | **Sí** | [ADMIN_GUIDE.md](ADMIN_GUIDE.md) |
| 12.c | Arquitectura | **Sí** | [ARCHITECTURE.md](ARCHITECTURE.md) · [K8S.md](K8S.md) |
| 12.d | Patrones LLM | **Sí** | [PATTERNS.md](PATTERNS.md) |
| 12.e | Helm chart | **Sí** | [HELM.md](HELM.md) (plataforma Helm; app Kustomize) |
| 12.f | Dockerfiles | **Sí** | [DOCKER.md](DOCKER.md) |
| 12.g | YAMLs | **Sí** | [YAMLS.md](YAMLS.md) |
| 12.h | Resultados de pruebas | **Sí** | [TEST_RESULTS.md](TEST_RESULTS.md) · `evidence/` |
| 12.i | Estrategias autoscaling | **Sí** | [AUTOSCALING.md](AUTOSCALING.md) |
| 12.j | Cálculo de costos | **Sí** | [COST.md](COST.md) |
| 12.k | Problemas + mitigaciones | **Sí** | [ISSUES.md](ISSUES.md) |
| 12.l | Diagramas formales | **Sí** | Mermaid en docs anteriores |

---

## Tabla de evaluación (project.md)

Autoevaluación con evidencia: [`docs/EVALUATION.md`](EVALUATION.md).

| # | Componente | Máx | Cobertura | Evidencia corta |
|---|------------|-----|-----------|-----------------|
| 1 | Caso de uso | 10 | Cubierto | USE_CASE.md · KPIs · API live |
| 2 | Modelo + infra | 10 | Cubierto | MODEL.md |
| 3 | Patrones LLM | 10 | Cubierto | PATTERNS.md · tests |
| 4 | Docker | 8 | Cubierto | DOCKER.md · Trivy 0 |
| 5 | Orquestación K8s | 8 | Parcial→alto | K8S.md (GPU Operator runtime No) |
| 6 | Arquitectura K8s | 10 | Cubierto | ARCHITECTURE.md |
| 7 | Pipeline serving | 10 | Cubierto | PIPELINE.md · e2e |
| 8 | GPU Serving | 6 | **Parcial** | GPU.md (cuota 0) |
| 9 | CI/CD | 6 | Cubierto | CICD.md |
| 10 | Costos | 7 | Cubierto | COST.md |
| 11 | Observabilidad | 7 | Cubierto | OBSERVABILITY.md |
| 12 | Documentación | 8 | Cubierto | docs/README.md |

---

## Próximos pasos (bloqueados / pendientes)

1. **Redeploy gateway** (`VERSION` nueva + `03`/`04` o `make cicd`) → UI KPIs + router/guardrails en nip.io (hoy `/ui/config` y `/ui/kpis` = Not Found).
2. **Cuota GPU** → `ENABLE_GPU=true` → Operator + DCGM + HPA `gpu_utilization` (cierra Parciales §1.2, §5, §8).
3. (Opcional) Spot GPU cuando cuota Spot G/VT > 0.

---

## Historial breve

| Fecha | Qué se registró |
|-------|-----------------|
| 2026-12-05 | Paso 1 documentado: API+4 modelos Sí; K8s Sí / GPU autoscaling No (cuota); HPA parcial; VPA/anti-affinity/canary Sí; GPU Operator No; KPIs CPU Sí salvo GPU util y $/h GPU. |
| 2026-12-05 | §2: preguntas abiertas (modelo, quant, servidor, cloud); sin implementar. |
| 2026-12-05 | §2 cerrado: Llama small + Q4 + Ollama (recomendado) + EKS · `docs/MODEL.md`. |
| 2026-12-05 | §3: Router + Guardrail + Context · `docs/PATTERNS.md` + código guardrails; tests 22 OK. |
| 2026-12-05 | §4: Docker documentado · `docs/DOCKER.md` (multi-stage, slim/non-root, GPU base, Secrets, Trivy). |
| 2026-12-05 | §5: K8s EKS documentado · `docs/K8S.md`; GPU pods/nodeSelector Parcial (cuota). |
| 2026-12-05 | §6: arquitectura Mermaid · `docs/ARCHITECTURE.md`; mesh/RAG N/A; GPU pool/operator Parcial. |
| 2026-12-05 | §7: pipeline Ollama · `docs/PIPELINE.md`; exps concurrency Sí CPU; GPU frag/spec N/A o No. |
| 2026-12-05 | §7 aclarado: pipeline live E2E smoke + evidence `pipeline-e2e-20261205-1840.txt`. |
| 2026-12-05 | §8: GPU infra + best practices · `docs/GPU.md`; power rules + g4dn precio; cuota 0. |
| 2026-12-05 | §9: CI/CD · `docs/CICD.md` + `ci-pipeline.sh` + k6 + health en 04-deploy. |
| 2026-12-05 | §10: costos · `docs/COST.md` + `GPU_SPOT` en setup. |
| 2026-12-05 | §11: observabilidad · `docs/OBSERVABILITY.md`; alerts 800ms/throttle/restarts; rules applied. |
| 2026-12-05 | §12: docs finales · índice `docs/README.md` + USER/ADMIN/HELM/YAML/AUTOSCALING/TESTS/ISSUES + README raíz. |
| 2026-12-05 | Rúbrica evaluación · `docs/EVALUATION.md` (100 pts mapeados; gap principal GPU). |
| 2026-12-05 | UI chat en gateway `/` y `/ui` (`app/static/index.html`); requiere redeploy para EKS. |
| 2026-12-05 | Guía de presentación por rúbrica · `docs/GUIA_PRESENTACION.md`. |
| 2026-12-05 | USER_GUIDE: sección Ver Grafana (port-forward + secret + dashboard KPIs). |
| 2026-12-05 | Guía al abrir cada archivo · `docs/GUIA_EXPLICAR_ARCHIVOS.md`. |
| 2026-12-05 | Guías de expo alineadas a tabla evaluación §1–12 (`project.md`). |
| 2026-12-05 | GUIA_PRESENTACION ampliada: evidencia desarrollada por cada pt de la rúbrica. |
| 2026-12-05 | Docs §2–11 acortados (MODEL…OBSERVABILITY): tablas + Mermaid, sin relleno. |
| 2026-12-05 | Caso de uso §1 · `docs/USE_CASE.md` (problema, solución, KPIs, diagrama). |
| 2026-12-05 | UI KPIs: P50/P90/P99, tok/s, throughput, errores, $/h · `GET /ui/kpis`. |
| 2026-12-05 | Revisión global steps: desarrollado OK; gaps = cuota GPU + redeploy nip.io. |
