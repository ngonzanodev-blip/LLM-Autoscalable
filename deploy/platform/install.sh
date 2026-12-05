#!/usr/bin/env bash
# Instala los componentes de plataforma que necesita el proyecto (idempotente).
# Requisitos: kubectl con contexto del clúster, helm >= 3.12.
#
#   ./deploy/platform/install.sh            # clúster con GPU
#   SKIP_GPU=1 ./deploy/platform/install.sh # clúster local sin GPU (dev)
set -euo pipefail
cd "$(dirname "$0")"

helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add nvidia https://helm.ngc.nvidia.com/nvidia
helm repo add fairwinds-stable https://charts.fairwinds.com/stable
helm repo add argo https://argoproj.github.io/argo-helm
helm repo update

echo "==> Ingress NGINX (entrada + división de tráfico canary)"
helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx \
  -n ingress-nginx --create-namespace --wait

echo "==> Prometheus + Grafana (métricas para HPA y análisis canary)"
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace -f values/kube-prometheus-stack.yaml --wait

if [[ "${SKIP_GPU:-0}" != "1" ]]; then
  echo "==> NVIDIA GPU Operator (driver, device plugin, DCGM exporter)"
  helm upgrade --install gpu-operator nvidia/gpu-operator \
    -n gpu-operator --create-namespace -f values/gpu-operator.yaml --wait --timeout 15m
fi

echo "==> Prometheus Adapter (métricas custom/external para HPA)"
helm upgrade --install prometheus-adapter prometheus-community/prometheus-adapter \
  -n monitoring -f values/prometheus-adapter.yaml --wait

echo "==> Vertical Pod Autoscaler"
helm upgrade --install vpa fairwinds-stable/vpa \
  -n vpa --create-namespace -f values/vpa.yaml --wait

echo "==> Argo Rollouts (canary deployments)"
helm upgrade --install argo-rollouts argo/argo-rollouts \
  -n argo-rollouts --create-namespace --set dashboard.enabled=true --wait

echo "==> Verificación"
kubectl get --raw "/apis/custom.metrics.k8s.io/v1beta1" >/dev/null && echo "custom.metrics OK"
kubectl get --raw "/apis/external.metrics.k8s.io/v1beta1" >/dev/null && echo "external.metrics OK"
if [[ "${SKIP_GPU:-0}" != "1" ]]; then
  kubectl get nodes -L nvidia.com/gpu.product -l nvidia.com/gpu.present=true
fi
