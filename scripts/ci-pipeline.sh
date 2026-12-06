#!/usr/bin/env bash
# Pipeline CI/CD §9 (orquestación): build Docker → ECR → deploy Kustomize/Rollouts → health → carga.
#
#   ./scripts/ci-pipeline.sh              # build + deploy + health
#   ./scripts/ci-pipeline.sh --skip-build # solo deploy + health
#   LOADTEST=1 ./scripts/ci-pipeline.sh   # + loadtest.py al final
#   K6=1 ./scripts/ci-pipeline.sh         # + k6-smoke.js (requiere k6 en PATH)
set -euo pipefail
cd "$(dirname "$0")/.."
source deploy/aws/config.env
export AWS_REGION AWS_DEFAULT_REGION="$AWS_REGION" AWS_PROFILE="${AWS_PROFILE:-dev}"
export PATH="${HOME}/.local/bin:${PATH}"

SKIP_BUILD=0
for a in "$@"; do [[ "$a" == "--skip-build" ]] && SKIP_BUILD=1; done

step() { echo -e "\n==> $*"; }

if (( !SKIP_BUILD )); then
  step "1/4 Build Docker + push ECR (CodeBuild)"
  ./deploy/aws/03-build-push.sh
else
  step "1/4 Build omitido (--skip-build)"
fi

step "2/4 Deploy Kustomize + Argo Rollouts (canary)"
./deploy/aws/04-deploy.sh

# DOMAIN puede haberse calculado dentro de 04; re-lee overlay o nip.io conocido
DOMAIN_FILE=deploy/k8s/overlays/eks/kustomization.yaml
if [[ -f "$DOMAIN_FILE" ]]; then
  DOMAIN=$(grep -E 'value: llm\.' "$DOMAIN_FILE" | head -1 | sed 's/.*value: //' | tr -d ' "' || true)
fi
DOMAIN="${DOMAIN:-llm.3.12.10.204.nip.io}"

step "3/4 Health checks"
curl -skf --max-time 15 "https://$DOMAIN/healthz" | tee /tmp/llm-healthz.json
echo
curl -skf --max-time 15 "https://$DOMAIN/readyz" | tee /tmp/llm-readyz.json
echo

KEY=$(aws secretsmanager get-secret-value --secret-id llm-gateway/api-keys \
  --query SecretString --output text \
  | python3 -c "import json,sys; print(json.load(sys.stdin)[0])")

if [[ "${LOADTEST:-0}" == "1" ]]; then
  step "4/4 Load test (scripts/loadtest.py)"
  gateway/.venv/bin/python scripts/loadtest.py \
    --url "https://$DOMAIN" --api-key "$KEY" --insecure \
    --stages "20s:1,30s:2,20s:1" --max-tokens 32 \
    --json "docs/evidence/loadtest-ci-$(date +%Y%m%d-%H%M).json"
elif [[ "${K6:-0}" == "1" ]]; then
  step "4/4 Load test (k6)"
  command -v k6 >/dev/null || { echo "Instala k6 o usa LOADTEST=1"; exit 1; }
  k6 run -e "BASE_URL=https://$DOMAIN" -e "API_KEY=$KEY" scripts/k6-smoke.js
else
  step "4/4 Load test omitido (pon LOADTEST=1 o K6=1)"
fi

echo -e "\n✅ CI/CD pipeline OK → https://$DOMAIN"
