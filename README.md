# LLM Autoscalable

API LLM en Python (FastAPI, **OpenAI-compatible**) sobre modelos open-source (Ollama:
`llama3.2`, `llama3.1`, `mistral`, `phi3:mini`), servida en Kubernetes con autoscaling de GPU:
**HPA · VPA · NVIDIA GPU Operator · Pod Anti-Affinity · Canary (Argo Rollouts)**.

Arquitectura detallada: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

```
gateway/        API Python (FastAPI) + tests + Dockerfile
inference/      Imagen Ollama con el modelo incluido + warm-up
deploy/
  platform/     Helm values + install.sh (GPU Operator, Prometheus, adapter, VPA, Argo, NGINX)
  aws/          Scripts EKS (01 infra · 02 plataforma · 03 imágenes · 04 deploy · 99 destroy)
  k8s/base/     Manifiestos (Rollouts, HPA, VPA, PDB, NetworkPolicy, PodMonitor, Analysis)
  k8s/components/argo-rollouts/  Config de kustomize para Argo Rollouts
  k8s/overlays/ dev (sin GPU) · prod (GPU) · eks (generado por los scripts)
```

## 1. Local (con el Ollama ya instalado)

```bash
ollama serve                       # en otra terminal
make install
cp gateway/.env.example gateway/.env
make run                           # http://localhost:8000/docs
make test
```

```bash
curl localhost:8000/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"llama3.2","messages":[{"role":"user","content":"Hola"}]}'

# streaming SSE
curl -N localhost:8000/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Cuenta hasta 5"}],"stream":true}'
```

Con el SDK de OpenAI:

```python
from openai import OpenAI
client = OpenAI(base_url="http://localhost:8000/v1", api_key="dev-key")
r = client.chat.completions.create(model="llama3.2", messages=[{"role": "user", "content": "Hola"}])
print(r.choices[0].message.content)
```

## 2. Kubernetes

```bash
# 1) Plataforma (una vez por clúster)
make platform                        # o SKIP_GPU=1 ./deploy/platform/install.sh en local

# 2) Imágenes
make build REGISTRY=ghcr.io/mi-org MODEL=llama3.2
docker push ghcr.io/mi-org/llm-gateway:1.0.0
docker push ghcr.io/mi-org/llm-inference:llama3.2-v1

# 3) Despliegue
make deploy ENV=prod                 # o ENV=dev (CPU, namespace llm-dev)

# 4) Observar autoscaling
kubectl -n llm get hpa,vpa
kubectl get --raw "/apis/custom.metrics.k8s.io/v1beta1/namespaces/llm/pods/*/llm_inflight_requests"
```

### Canary

```bash
kubectl argo rollouts set image llm-gateway gateway=ghcr.io/mi-org/llm-gateway:1.1.0 -n llm
make canary-status ENV=prod          # 10% → 25% → 50% → 100%, análisis automático
make abort ENV=prod                  # rollback manual si hace falta
```

Cambiar de modelo = canary de inferencia:

```bash
make build-inference MODEL=llama3.1
kubectl argo rollouts set image llm-inference ollama=ghcr.io/mi-org/llm-inference:llama3.1-v1 -n llm
```

## Configuración (variables `LLM_*`)

| Variable | Default | Descripción |
|---|---|---|
| `LLM_BACKEND` | `ollama` | `ollama` u `openai` (vLLM/TGI) |
| `LLM_BACKEND_URL` | `http://localhost:11434` | URL del motor de inferencia |
| `LLM_DEFAULT_MODEL` | `llama3.2` | Modelo si la petición no indica uno |
| `LLM_ALLOWED_MODELS` | `["llama3.2",...]` | Lista blanca (JSON) |
| `LLM_MAX_CONCURRENCY` | `32` | Peticiones simultáneas por pod |
| `LLM_QUEUE_TIMEOUT_S` | `2` | Espera máxima por slot antes de 429 |
| `LLM_MAX_TOKENS_LIMIT` | `4096` | Tope de `max_tokens` |
| `LLM_API_KEYS` | `[]` | API keys (JSON). Vacío = sin auth |

Antes de producción: reemplaza `ghcr.io/your-org`, `llm.your-domain.com` y el `ClusterSecretStore`.

## 3. AWS (EKS)

```bash
aws login                                             # sesión en la cuenta destino (región us-east-2: la SCP bloquea el resto)
cp deploy/aws/config.env.example deploy/aws/config.env   # completa tus valores

./deploy/aws/01-setup-aws.sh        # ECR, Secrets Manager, clúster EKS (+ node group GPU si ENABLE_GPU=true)
./deploy/aws/02-install-platform.sh # Cluster Autoscaler, NGINX/NLB, Prometheus, adapter, VPA, Argo, cert-manager, ESO (+ GPU Operator)
./deploy/aws/03-build-push.sh       # imágenes amd64 -> ECR
./deploy/aws/04-deploy.sh           # overlay eks + despliegue (dominio automático nip.io)
./deploy/aws/99-destroy.sh          # elimina el clúster
```

**Dos fases**: con `ENABLE_GPU=false` todo corre en CPU (Ollama en CPU) para validar HPA, VPA,
canary y anti-affinity. Cuando se aprueba la cuota *Running On-Demand G and VT instances*,
pon `ENABLE_GPU=true` y re-ejecuta 01, 02 y 04: se añade el node group `g5.xlarge` y el GPU Operator.
