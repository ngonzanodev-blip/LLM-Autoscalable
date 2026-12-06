#!/usr/bin/env bash
# Crea la infraestructura en AWS (idempotente: se puede re-ejecutar).
#  - ECR (imágenes) y Secrets Manager (API keys)
#  - Clúster EKS con eksctl: node group CPU, Pod Identity, OIDC
#  - Node group GPU (solo si ENABLE_GPU=true) -> re-ejecutar este script tras aprobar la cuota
set -euo pipefail
cd "$(dirname "$0")"
[[ -f config.env ]] || { echo "Falta deploy/aws/config.env (copia config.env.example)"; exit 1; }
source ./config.env
export AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION"

step() { echo -e "\n==> $*"; }

step "Verificando identidad AWS"
CURRENT=$(aws sts get-caller-identity --query Account --output text)
[[ "$CURRENT" == "$AWS_ACCOUNT_ID" ]] || {
  echo "Sesión en la cuenta $CURRENT, pero config.env dice $AWS_ACCOUNT_ID. Ejecuta 'aws login'."; exit 1; }

if [[ "$ENABLE_GPU" == "true" ]]; then
  # On-Demand: L-DB2E81BA · Spot: L-3819A6DF (All G and VT Spot Instance Requests)
  if [[ "${GPU_SPOT:-false}" == "true" ]]; then
    step "Verificando cuota GPU Spot (All G and VT Spot Instance Requests)"
    QUOTA_CODE=L-3819A6DF
    QUOTA_LABEL="Spot G/VT"
  else
    step "Verificando cuota GPU On-Demand (Running On-Demand G and VT instances)"
    QUOTA_CODE=L-DB2E81BA
    QUOTA_LABEL="On-Demand G/VT"
  fi
  QUOTA=$(aws service-quotas get-service-quota --service-code ec2 --quota-code "$QUOTA_CODE" \
            --query 'Quota.Value' --output text)
  NEEDED=$(( GPU_MAX * 4 ))
  echo "Cuota $QUOTA_LABEL ($QUOTA_CODE): $QUOTA vCPU — necesarias para GPU_MAX=$GPU_MAX: ~$NEEDED vCPU"
  awk -v q="$QUOTA" -v n="$NEEDED" 'BEGIN{exit !(q>=n)}' || {
    echo "Cuota insuficiente ($QUOTA_LABEL=$QUOTA). Solicita aumento o deja ENABLE_GPU=false."; exit 1; }
fi

step "ECR: repositorios de imágenes"
for repo in llm-gateway llm-inference; do
  aws ecr describe-repositories --repository-names "$repo" >/dev/null 2>&1 ||
    aws ecr create-repository --repository-name "$repo" \
      --image-scanning-configuration scanOnPush=true \
      --image-tag-mutability IMMUTABLE >/dev/null
  echo "  $repo OK"
done

step "Secrets Manager: API keys del gateway"
if ! aws secretsmanager describe-secret --secret-id llm-gateway/api-keys >/dev/null 2>&1; then
  # Key aleatoria inicial. No se imprime: léela con el comando del final.
  aws secretsmanager create-secret --name llm-gateway/api-keys \
    --description "API keys del LLM gateway (JSON array)" \
    --secret-string "[\"$(openssl rand -hex 32)\"]" >/dev/null
fi
echo "  llm-gateway/api-keys OK"

step "Generando cluster.yaml (eksctl)"
GPU_NODEGROUP=""
if [[ "$ENABLE_GPU" == "true" ]]; then
GPU_SPOT_LINE=""
if [[ "${GPU_SPOT:-false}" == "true" ]]; then
  GPU_SPOT_LINE="    spot: true"
fi
GPU_NODEGROUP=$(cat <<EOF
  # AMI EKS AL2023 NVIDIA: trae driver y container toolkit. El GPU Operator añade
  # device plugin, GPU Feature Discovery y DCGM exporter (métricas para el HPA).
  - name: gpu
    instanceType: $GPU_INSTANCE
    amiFamily: AmazonLinux2023
    minSize: $GPU_MIN
    maxSize: $GPU_MAX
    desiredCapacity: $GPU_MIN
    volumeSize: 200
    volumeType: gp3
    privateNetworking: true
    propagateASGTags: true
$GPU_SPOT_LINE
    labels:
      role: gpu
      nvidia.com/gpu.present: "true"
    taints:
      - key: nvidia.com/gpu
        value: "present"
        effect: NoSchedule
EOF
)
fi

cat > cluster.yaml <<EOF
# Generado por 01-setup-aws.sh — no editar a mano.
apiVersion: eksctl.io/v1alpha5
kind: ClusterConfig
metadata:
  name: $CLUSTER
  region: $AWS_REGION
  tags:
    project: llm-autoscalable

iam:
  withOIDC: true
  # EKS Pod Identity: permisos IAM por ServiceAccount, sin claves estáticas.
  podIdentityAssociations:
    - namespace: external-secrets
      serviceAccountName: external-secrets
      permissionPolicy:
        Version: "2012-10-17"
        Statement:
          - Effect: Allow
            Action: ["secretsmanager:GetSecretValue", "secretsmanager:DescribeSecret"]
            Resource: "arn:aws:secretsmanager:$AWS_REGION:$AWS_ACCOUNT_ID:secret:llm-gateway/api-keys-*"
    - namespace: kube-system
      serviceAccountName: cluster-autoscaler
      wellKnownPolicies:
        autoScaler: true

addons:
  - name: vpc-cni
  - name: coredns
  - name: kube-proxy
  - name: eks-pod-identity-agent

managedNodeGroups:
  - name: cpu
    instanceType: $CPU_INSTANCE
    minSize: $CPU_MIN
    maxSize: $CPU_MAX
    desiredCapacity: $CPU_MIN
    volumeSize: 80
    volumeType: gp3
    privateNetworking: true
    propagateASGTags: true
    labels:
      role: cpu
$GPU_NODEGROUP
EOF

if ! eksctl get cluster --name "$CLUSTER" --region "$AWS_REGION" >/dev/null 2>&1; then
  step "Creando clúster EKS $CLUSTER (~20 min)"
  # El device plugin lo gestiona el GPU Operator, no eksctl.
  eksctl create cluster -f cluster.yaml --install-nvidia-plugin=false
else
  step "El clúster ya existe; creando node groups nuevos si faltan"
  eksctl create nodegroup -f cluster.yaml --install-nvidia-plugin=false
fi

step "kubeconfig"
aws eks update-kubeconfig --name "$CLUSTER" --region "$AWS_REGION"
kubectl get nodes -L role,node.kubernetes.io/instance-type

cat <<EOF

✅ Infraestructura lista.
   Clúster:  $CLUSTER ($AWS_REGION)   GPU: $ENABLE_GPU
   ECR:      $AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com/{llm-gateway,llm-inference}
   API key:  aws secretsmanager get-secret-value --secret-id llm-gateway/api-keys --query SecretString --output text

Siguiente: ./deploy/aws/02-install-platform.sh
EOF
