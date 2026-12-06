# Helm charts (plataforma)

La **aplicación** se despliega con **Kustomize** (`deploy/k8s/`), no con un chart propio.  
Helm se usa para componentes de plataforma (`deploy/aws/02-install-platform.sh` / `deploy/platform/`).

| Chart | Release / ns | Rol |
|-------|--------------|-----|
| metrics-server | kube-system | Métricas para VPA / `kubectl top` (o addon EKS) |
| cluster-autoscaler | kube-system | Escala nodos EC2 |
| ingress-nginx | ingress-nginx | Ingress + NLB |
| kube-prometheus-stack | monitoring | Prometheus, Grafana, Alertmanager |
| prometheus-adapter | monitoring | Métricas custom → HPA |
| nvidia/gpu-operator | gpu-operator | Device plugin + DCGM (si `ENABLE_GPU`) |
| fairwinds VPA | vpa | Vertical Pod Autoscaler |
| argo-rollouts | argo-rollouts | Canary |
| cert-manager | cert-manager | TLS Let's Encrypt |
| external-secrets | external-secrets | Secrets Manager → K8s |

Values: `deploy/platform/values/*.yaml`  
Instalación: `./deploy/aws/02-install-platform.sh` o `make platform`.

App overlays: [YAMLS.md](YAMLS.md).
