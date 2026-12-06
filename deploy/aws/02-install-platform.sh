#!/usr/bin/env bash
# Instala los componentes de plataforma en EKS (idempotente).
set -euo pipefail
cd "$(dirname "$0")"
source ./config.env
PLATFORM=../platform

step() { echo -e "\n==> $*"; }

helm repo add ingress-nginx https://kubernetes.github.io/ingress-nginx
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add nvidia https://helm.ngc.nvidia.com/nvidia
helm repo add fairwinds-stable https://charts.fairwinds.com/stable
helm repo add argo https://argoproj.github.io/argo-helm
helm repo add jetstack https://charts.jetstack.io
helm repo add external-secrets https://charts.external-secrets.io
helm repo add autoscaler https://kubernetes.github.io/autoscaler
helm repo add metrics-server https://kubernetes-sigs.github.io/metrics-server/
helm repo update

step "metrics-server (requerido por VPA y kubectl top)"
# EKS ya puede traerlo como managed addon (managed-by=EKS). No reinstalar con Helm.
if kubectl -n kube-system get deploy metrics-server >/dev/null 2>&1; then
  echo "  metrics-server ya presente (addon EKS o release previo); se omite Helm"
else
  helm upgrade --install metrics-server metrics-server/metrics-server -n kube-system --wait
fi

step "Cluster Autoscaler (añade/quita nodos EC2 según pods Pending)"
helm upgrade --install cluster-autoscaler autoscaler/cluster-autoscaler -n kube-system \
  --set autoDiscovery.clusterName="$CLUSTER" \
  --set awsRegion="$AWS_REGION" \
  --set rbac.serviceAccount.name=cluster-autoscaler \
  --set extraArgs.balance-similar-node-groups=true \
  --set extraArgs.skip-nodes-with-system-pods=false \
  --wait

step "Ingress NGINX detrás de un Network Load Balancer"
helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx \
  -n ingress-nginx --create-namespace \
  --set controller.replicaCount=2 \
  --set-string controller.service.annotations."service\.beta\.kubernetes\.io/aws-load-balancer-type"=nlb \
  --wait

step "Prometheus + Grafana"
helm upgrade --install kube-prometheus-stack prometheus-community/kube-prometheus-stack \
  -n monitoring --create-namespace -f "$PLATFORM/values/kube-prometheus-stack.yaml" --wait

if [[ "$ENABLE_GPU" == "true" ]]; then
  step "NVIDIA GPU Operator (modo EKS AL2023)"
  helm upgrade --install gpu-operator nvidia/gpu-operator \
    -n gpu-operator --create-namespace -f "$PLATFORM/values/gpu-operator-eks.yaml" \
    --wait --timeout 15m
else
  echo -e "\n(ENABLE_GPU=false: se omite el GPU Operator)"
fi

step "Prometheus Adapter (métricas custom/external para HPA)"
helm upgrade --install prometheus-adapter prometheus-community/prometheus-adapter \
  -n monitoring -f "$PLATFORM/values/prometheus-adapter.yaml" --wait

step "Vertical Pod Autoscaler"
helm upgrade --install vpa fairwinds-stable/vpa \
  -n vpa --create-namespace -f "$PLATFORM/values/vpa.yaml" --wait

step "Argo Rollouts (canary)"
helm upgrade --install argo-rollouts argo/argo-rollouts \
  -n argo-rollouts --create-namespace --set dashboard.enabled=true --wait

step "cert-manager + ClusterIssuer Let's Encrypt"
helm upgrade --install cert-manager jetstack/cert-manager \
  -n cert-manager --create-namespace --set crds.enabled=true --wait
sed "s|__EMAIL__|$LETSENCRYPT_EMAIL|" "$PLATFORM/common/cluster-issuer.yaml" | kubectl apply -f -

step "External Secrets + ClusterSecretStore (AWS Secrets Manager vía Pod Identity)"
helm upgrade --install external-secrets external-secrets/external-secrets \
  -n external-secrets --create-namespace --wait
sed "s|__REGION__|$AWS_REGION|" "$PLATFORM/eks/cluster-secret-store.yaml" | kubectl apply -f -

step "Verificación"
kubectl get --raw "/apis/custom.metrics.k8s.io/v1beta1" >/dev/null && echo "custom.metrics OK"
kubectl get --raw "/apis/external.metrics.k8s.io/v1beta1" >/dev/null && echo "external.metrics OK"
kubectl get clustersecretstore default
[[ "$ENABLE_GPU" == "true" ]] && kubectl get nodes -l nvidia.com/gpu.present=true -L nvidia.com/gpu.product
kubectl -n ingress-nginx get svc ingress-nginx-controller

echo -e "\n✅ Plataforma lista. Siguiente: ./deploy/aws/03-build-push.sh"
