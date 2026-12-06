# YAMLs de la aplicación (Kustomize)

Raíz: `deploy/k8s/`

```
base/
  gateway/     rollout, service, ingress, hpa, vpa, configmap, pdb, networkpolicy, podmonitor
  inference/   rollout, service, hpa, vpa, pdb, networkpolicy
  analysis/    AnalysisTemplate canary
  observability/  PrometheusRule, Grafana dashboard ConfigMap
  namespace.yaml
overlays/
  prod/        ExternalSecret, réplicas prod, dominio
  eks/         Generado por 04-deploy.sh (+ patch CPU si sin GPU)
  dev/         Entorno local/dev
components/
  argo-rollouts/  nameReference para imágenes en Rollouts
```

Aplicar:

```bash
kubectl apply -k deploy/k8s/overlays/eks    # tras 04-deploy.sh
# o
./deploy/aws/04-deploy.sh
```

Validar: `kubectl kustomize deploy/k8s/overlays/eks | less`
