#!/usr/bin/env bash
# Genera el overlay EKS con tus valores y despliega la aplicación.
set -euo pipefail
cd "$(dirname "$0")/../.."
source deploy/aws/config.env
REG="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
OVERLAY=deploy/k8s/overlays/eks

if [[ "${DOMAIN:-auto}" == "auto" || -z "${DOMAIN:-}" ]]; then
  LB_HOST=$(kubectl -n ingress-nginx get svc ingress-nginx-controller \
              -o jsonpath='{.status.loadBalancer.ingress[0].hostname}')
  [[ -n "$LB_HOST" ]] || { echo "El NLB aún no tiene hostname; espera 1-2 min y reintenta."; exit 1; }
  # Las IPs de un NLB son estáticas por zona: sirven para nip.io.
  LB_IP=""
  for _ in $(seq 1 30); do
    LB_IP=$(dig +short "$LB_HOST" | grep -E '^[0-9.]+$' | head -1 || true)
    [[ -n "$LB_IP" ]] && break
    echo "  esperando DNS del NLB ($LB_HOST)..."; sleep 10
  done
  [[ -n "$LB_IP" ]] || { echo "No se pudo resolver $LB_HOST"; exit 1; }
  DOMAIN="llm.${LB_IP}.nip.io"
  echo "==> DOMAIN=auto -> $DOMAIN"
fi

if [[ "$ENABLE_GPU" == "true" ]]; then
  CPU_PATCHES=""
else
  # Fase 1 (sin GPU): Ollama en CPU y HPA de inference solo por cola de peticiones.
  CPU_PATCHES=$(cat <<'EOF'
  - path: patch-inference-cpu.yaml
    target: { kind: Rollout, name: llm-inference }
  - target: { kind: HorizontalPodAutoscaler, name: llm-inference }
    patch: |-
      - op: remove
        path: /spec/metrics/0
EOF
)
fi

echo "==> Generando $OVERLAY/kustomization.yaml (GPU=$ENABLE_GPU)"
{
  sed -e "s|__REG__|$REG|g" \
      -e "s|__VERSION__|$VERSION|g" \
      -e "s|__INFERENCE_TAG__|$INFERENCE_TAG|g" \
      -e "s|__DOMAIN__|$DOMAIN|g" \
      -e "s|__GPU_MAX__|$GPU_MAX|g" \
      -e "s|__GPU_ENABLED__|$ENABLE_GPU|g" \
      "$OVERLAY/kustomization.yaml.tpl"
  echo "$CPU_PATCHES"
} > "$OVERLAY/kustomization.yaml"

echo "==> Validando"
kubectl kustomize "$OVERLAY" > /dev/null

echo "==> Desplegando"
kubectl apply -k "$OVERLAY"

echo "==> Esperando réplicas (inference tarda: carga el modelo en memoria)"
kubectl argo rollouts status llm-inference -n llm --timeout 20m
kubectl argo rollouts status llm-gateway -n llm --timeout 10m

kubectl -n llm get pods -o wide
kubectl -n llm get hpa,vpa

echo "==> Health checks (probes K8s + HTTP público)"
kubectl -n llm wait --for=condition=Ready pod -l app.kubernetes.io/name=llm-gateway --timeout=120s
kubectl -n llm wait --for=condition=Ready pod -l app.kubernetes.io/name=llm-inference --timeout=120s
# TLS puede tardar: reintentos a /healthz y /readyz
for i in $(seq 1 30); do
  if curl -skf --max-time 10 "https://$DOMAIN/healthz" >/dev/null \
     && curl -skf --max-time 10 "https://$DOMAIN/readyz" >/dev/null; then
    echo "  healthz/readyz OK (intento $i)"
    break
  fi
  echo "  esperando TLS/health ($i/30)..."; sleep 10
  if [[ "$i" -eq 30 ]]; then
    echo "⚠️  health HTTP no respondió a tiempo; pods Ready sí. Revisa Ingress/cert-manager."
  fi
done

cat <<EOF

✅ Desplegado en https://$DOMAIN
Prueba (el certificado TLS puede tardar 1-3 min):
  KEY=\$(aws secretsmanager get-secret-value --secret-id llm-gateway/api-keys --query SecretString --output text | python3 -c 'import json,sys;print(json.load(sys.stdin)[0])')
  curl https://$DOMAIN/v1/chat/completions -H "Authorization: Bearer \$KEY" \\
    -H 'Content-Type: application/json' -d '{"messages":[{"role":"user","content":"Hola"}]}'
  # Carga: make loadtest URL=https://$DOMAIN
  # o k6:  k6 run -e BASE_URL=https://$DOMAIN -e API_KEY=\$KEY scripts/k6-smoke.js
EOF
