# LLM Autoscalable

API LLM open-source autoscalable en **Amazon EKS**: gateway FastAPI + Ollama (multi-modelo Q4), con HPA/canary, observabilidad y CI/CD.

**API (si ya está desplegado):** https://llm.3.12.10.204.nip.io · `GET /healthz`  
**UI chat:** https://llm.3.12.10.204.nip.io/ (pega la API key en el formulario)

---

## Stack

| Capa | Tecnología |
|------|------------|
| API / gateway | **FastAPI** (Python 3.12), compatible OpenAI (`/v1/chat/completions`, `/v1/models`) |
| Inferencia | **Ollama** · modelos GGUF **Q4** |
| Modelo principal | **Llama 3.2** (`llama3.2`); secundarios: Gemma, Mistral, Qwen |
| Contenedores | Docker multi-stage · imágenes en **Amazon ECR** |
| Orquestación | **Amazon EKS** (`us-east-2`, cluster `llm-prod`) · namespace `llm` |
| Edge | NGINX Ingress + **cert-manager** (TLS) · dominio **nip.io** |
| Deploy app | **Kustomize** + **Argo Rollouts** (canary) |
| Plataforma | **Helm** (Prometheus, Ingress, VPA, External Secrets, Metrics Server, …) |
| Autoscaling | HPA (gateway + inference) · VPA · Cluster Autoscaler |
| Secretos | **AWS Secrets Manager** + External Secrets Operator |
| CI/CD | **CodeBuild** → ECR → `kubectl apply -k` → canary → loadtest/k6 |
| Observabilidad | Prometheus + Grafana · PodMonitors · alertas KPI |
| GPU (diseño) | Node group **g5** (A10G) · NVIDIA GPU Operator · DCGM · HPA por `gpu_utilization` |
| Local | Ollama en host + `make run` · UI en http://localhost:8000/ |

Patrones en el gateway: **Inference Router** (`model=auto`), **Guardrails** y límites de contexto. Detalle: [docs/PATTERNS.md](docs/PATTERNS.md) · [docs/MODEL.md](docs/MODEL.md).

---

## Arquitectura

Flujo de datos:

```text
Cliente / SDK OpenAI
        │ HTTPS
        ▼
NGINX Ingress (+ TLS)
        │
        ▼
Gateway FastAPI  ── auth, router, guardrails, rate limits
        │  :11434
        ▼
Ollama (inference)  ── Llama / Gemma / Mistral / Qwen (Q4)
```

Alrededor del path de request:

- **Control de despliegue:** Argo Rollouts (canary) sobre gateway e inference.  
- **Escala:** HPA por carga; Cluster Autoscaler en nodos; VPA en gateway.  
- **Config / secretos:** ConfigMap + API keys desde Secrets Manager.  
- **Métricas:** Prometheus scrapea gateway/inference; Grafana para P50/P90/P99, tok/s, errores.  
- **Plano GPU:** node pool `g5` + GPU Operator + DCGM (activo solo con `ENABLE_GPU=true` y cuota &gt; 0; hoy el cluster corre en **CPU** por cuota G/VT = 0).

Sin service mesh ni RAG (fuera del caso de uso de serving).

Diagramas Mermaid y capas completas: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · pipeline E2E: [docs/PIPELINE.md](docs/PIPELINE.md).

---

## Desplegar desde una Mac nueva

Pasos de cero a cluster + API. Región fija del proyecto: **`us-east-2`**.

### 0. Requisitos de sistema

- macOS con terminal
- Cuenta AWS con permisos EKS/ECR/EC2/IAM/Secrets Manager/CodeBuild
- ~30–60 min la primera vez (EKS); el build de la imagen de inferencia (~14 GB) puede tardar más en CodeBuild

### 1. Herramientas (Homebrew)

```bash
# Si no tienes Homebrew:
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
# Sigue las instrucciones que imprime brew (PATH en zsh).

brew install awscli kubectl eksctl helm docker jq git python@3.12
# Docker Desktop o Colima (elige uno):
brew install --cask docker   # o: brew install colima docker && colima start

# kubectl argo rollouts plugin (canary)
brew install argoproj/tap/kubectl-argo-rollouts

# Asegura PATH (Apple Silicon suele necesitar esto)
echo 'export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"' >> ~/.zprofile
source ~/.zprofile

aws --version && kubectl version --client && eksctl version && helm version
```

Si `brew` no es tuyo o falla por permisos, instala los binarios en `~/.local/bin` y deja ese directorio en el `PATH` (mismo patrón que arriba).

### 2. Clonar el repo

```bash
git clone <URL-de-este-repo> LLM-Autoscalable
cd LLM-Autoscalable
```

### 3. Autenticación AWS

```bash
export AWS_REGION=us-east-2
export AWS_DEFAULT_REGION=us-east-2

# Login interactivo (AWS CLI v2 con AWS IAM Identity Center / o access keys)
aws configure --profile dev
# o, si usáis SSO / aws login en vuestra org:
# aws login --profile dev

export AWS_PROFILE=dev
aws sts get-caller-identity
# Anota el Account ID (12 dígitos)
```

### 4. Configurar el proyecto

```bash
cp deploy/aws/config.env.example deploy/aws/config.env
```

Edita `deploy/aws/config.env`:

| Variable | Qué poner |
|----------|-----------|
| `AWS_ACCOUNT_ID` | Tu Account ID (paso 3) |
| `AWS_REGION` | `us-east-2` |
| `LETSENCRYPT_EMAIL` | Tu email (certificados TLS) |
| `ENABLE_GPU` | `false` al inicio (sin cuota GPU) |
| `DOMAIN` | `auto` (nip.io sin comprar dominio) |

```bash
# Carga variables en la shell actual
set -a && source deploy/aws/config.env && set +a
export AWS_PROFILE=dev
```

### 5. Desplegar (orden obligatorio)

```bash
# 1) ECR + Secrets Manager + clúster EKS (CPU). ~20 min la primera vez
./deploy/aws/01-setup-aws.sh

# 2) Plataforma: Ingress, Prometheus, Argo Rollouts, VPA, CA, cert-manager...
./deploy/aws/02-install-platform.sh

# 3) Build imágenes → ECR (CodeBuild). Inference es pesada (~14 GB)
./deploy/aws/03-build-push.sh

# 4) App: Kustomize + Argo Rollouts + health checks
./deploy/aws/04-deploy.sh
```

Al final, `04-deploy.sh` imprime la URL `https://llm.<IP>.nip.io`.

**Alternativa orquestada** (después de tener `config.env` y AWS auth):

```bash
./scripts/ci-pipeline.sh
```

### 6. Verificar

```bash
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
export AWS_PROFILE=dev AWS_REGION=us-east-2

aws eks update-kubeconfig --name llm-prod --region us-east-2

kubectl -n llm get pods,ingress,hpa

# Health (sustituye el dominio que te dio el paso 4)
curl -sk https://llm.<IP>.nip.io/healthz

# Chat
KEY=$(aws secretsmanager get-secret-value --secret-id llm-gateway/api-keys \
  --query SecretString --output text \
  | python3 -c "import json,sys; print(json.load(sys.stdin)[0])")

curl -sk https://llm.<IP>.nip.io/v1/chat/completions \
  -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"llama3.2","messages":[{"role":"user","content":"hola"}],"max_tokens":32}'
```

### 7. (Opcional) Tests locales del gateway

```bash
make install
make test
```

### 8. (Opcional) GPU más adelante

Cuando la cuota *Running On-Demand G and VT* sea &gt; 0:

1. En `config.env`: `ENABLE_GPU=true` (opcional `GPU_SPOT=true`)
2. Re-ejecutar `01` → `02` → `04`  
Detalle: [docs/GPU.md](docs/GPU.md)

### 9. Destruir (cuidado)

```bash
./deploy/aws/99-destroy.sh
```

---

## Redeploy rápido (Mac ya configurada)

```bash
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
export AWS_PROFILE=dev AWS_REGION=us-east-2
set -a && source deploy/aws/config.env && set +a

./scripts/ci-pipeline.sh --skip-build   # solo si las imágenes ya están en ECR
# o con build: ./scripts/ci-pipeline.sh

make loadtest URL=https://llm.<IP>.nip.io
```

---

## Documentación

**Índice:** [docs/README.md](docs/README.md)

| Para… | Empieza aquí |
|-------|----------------|
| Usar la API | [docs/USER_GUIDE.md](docs/USER_GUIDE.md) |
| Operar el cluster | [docs/ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) |
| Avance del enunciado | [docs/steps.md](docs/steps.md) |
| Autoevaluación (100 pts) | [docs/EVALUATION.md](docs/EVALUATION.md) |
| Exponer (tabla evaluación 12 pts) | [docs/GUIA_PRESENTACION.md](docs/GUIA_PRESENTACION.md) |
| Antes/mientras al abrir cada archivo | [docs/GUIA_EXPLICAR_ARCHIVOS.md](docs/GUIA_EXPLICAR_ARCHIVOS.md) |
| Arquitectura / patrones | [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · [docs/PATTERNS.md](docs/PATTERNS.md) |

Enunciado: [project.md](project.md)
