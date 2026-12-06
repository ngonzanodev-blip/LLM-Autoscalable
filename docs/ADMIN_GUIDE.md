# Guía de Administrador — LLM Autoscalable

## Prerrequisitos

- AWS CLI (`aws login` / profile `dev`), región `us-east-2`
- `kubectl`, `eksctl`, Helm, Docker (opcional local)
- PATH: `export PATH="$HOME/.local/bin:$PATH"`

## Arranque / redeploy

```bash
cd /path/to/LLM-Autoscalable
cp deploy/aws/config.env.example deploy/aws/config.env   # si no existe
# Editar ACCOUNT_ID, ENABLE_GPU, VERSION, etc.

./deploy/aws/01-setup-aws.sh      # EKS + ECR + secrets (idempotente)
./deploy/aws/02-install-platform.sh
./deploy/aws/03-build-push.sh     # CodeBuild → ECR
./deploy/aws/04-deploy.sh         # Kustomize + Rollouts + health

# Orquestado
./scripts/ci-pipeline.sh
# o: make cicd
```

## API key

```bash
aws secretsmanager get-secret-value --secret-id llm-gateway/api-keys \
  --query SecretString --output text --profile dev --region us-east-2
```

Rotar: actualizar el secret JSON array; External Secrets refresca el Secret K8s (~1h o forzar sync).

## Operación diaria

| Tarea | Comando |
|-------|---------|
| Pods / Ingress | `kubectl -n llm get pods,ingress,hpa,vpa` |
| Canary | `make canary-status` · `make promote` · `make abort` |
| Logs gateway | `kubectl -n llm logs -l app.kubernetes.io/name=llm-gateway -f` |
| Loadtest | `make loadtest` · `make k6` |
| KPIs / Grafana | [USER_GUIDE — Ver Grafana](USER_GUIDE.md#ver-grafana-dashboard-de-kpis) · detalle [OBSERVABILITY.md](OBSERVABILITY.md) |
| Trivy | `make scan` |

## GPU

1. Cuota EC2 `L-DB2E81BA` (G and VT) > 0  
2. `ENABLE_GPU=true` (opcional `GPU_SPOT=true`) en `config.env`  
3. Re-ejecutar `01` → `02` → `04`  
Detalle: [GPU.md](GPU.md)

## Namespaces clave

| ns | Contenido |
|----|-----------|
| `llm` | App (gateway + inference) |
| `monitoring` | Prometheus / Grafana |
| `ingress-nginx` | Ingress Controller |
| `vpa` | VPA controllers |

## Seguridad

- No commitear `config.env` ni `.env` con keys  
- ECR tags IMMUTABLE + scanOnPush  
- Secrets vía AWS SM + External Secrets  
- Non-root en contenedores  

Más: [CICD.md](CICD.md) · [DOCKER.md](DOCKER.md) · [ISSUES.md](ISSUES.md)
