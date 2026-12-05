#!/usr/bin/env bash
# Elimina el clúster EKS y el NLB (evita costos). Conserva ECR y Secrets Manager.
set -euo pipefail
cd "$(dirname "$0")"
source ./config.env
read -r -p "¿Eliminar el clúster $CLUSTER de la cuenta $AWS_ACCOUNT_ID? Escribe el nombre para confirmar: " ans
[[ "$ans" == "$CLUSTER" ]] || { echo "Cancelado"; exit 1; }

# Primero el Ingress: así Kubernetes borra el NLB (si no, queda huérfano y bloquea la VPC).
helm uninstall ingress-nginx -n ingress-nginx 2>/dev/null || true
echo "Esperando a que se elimine el NLB..."; sleep 60

eksctl delete cluster -f cluster.yaml --wait
echo "✅ Clúster eliminado. ECR y Secrets Manager se conservan (coste ~0)."
