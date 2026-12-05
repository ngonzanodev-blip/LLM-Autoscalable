#!/usr/bin/env bash
# Construye y sube las imágenes a ECR (idempotente: omite tags que ya existen, ECR es inmutable).
#
#   BUILD_MODE=codebuild (default)  build en AWS CodeBuild (x86 nativo, sin usar tu disco ni emular amd64).
#                                   La imagen de inferencia pesa ~14 GB: construirla en el Mac es lento y
#                                   necesita mucho espacio libre.
#   BUILD_MODE=local                docker buildx --platform linux/amd64 en tu máquina.
set -euo pipefail
cd "$(dirname "$0")/../.."
source deploy/aws/config.env
REG="$AWS_ACCOUNT_ID.dkr.ecr.$AWS_REGION.amazonaws.com"
BUILD_MODE="${BUILD_MODE:-codebuild}"
step() { echo -e "\n==> $*"; }

tag_exists() { aws ecr describe-images --repository-name "$1" --image-ids imageTag="$2" >/dev/null 2>&1; }

BUILD_GATEWAY=1; BUILD_INFERENCE=1
tag_exists llm-gateway "$VERSION" && { echo "llm-gateway:$VERSION ya existe en ECR, se omite"; BUILD_GATEWAY=0; }
tag_exists llm-inference "$INFERENCE_TAG" && { echo "llm-inference:$INFERENCE_TAG ya existe en ECR, se omite"; BUILD_INFERENCE=0; }
if (( !BUILD_GATEWAY && !BUILD_INFERENCE )); then
  echo "Nada que construir. Para una versión nueva cambia VERSION / INFERENCE_TAG en config.env."; exit 0
fi

# ------------------------------------------------------------------ local
if [[ "$BUILD_MODE" == "local" ]]; then
  step "Login en ECR"
  aws ecr get-login-password | docker login --username AWS --password-stdin "$REG"
  if (( BUILD_GATEWAY )); then
    step "Gateway: $REG/llm-gateway:$VERSION"
    docker buildx build --platform linux/amd64 -t "$REG/llm-gateway:$VERSION" --push gateway
  fi
  if (( BUILD_INFERENCE )); then
    step "Inference ($MODELS): $REG/llm-inference:$INFERENCE_TAG  (~14 GB)"
    docker buildx build --platform linux/amd64 --build-arg MODELS="$MODELS" \
      -t "$REG/llm-inference:$INFERENCE_TAG" --push inference
  fi
  echo -e "\n✅ Imágenes subidas. Siguiente: ./deploy/aws/04-deploy.sh"; exit 0
fi

# ------------------------------------------------------------------ CodeBuild
BUCKET="llm-autoscalable-build-$AWS_ACCOUNT_ID-$AWS_REGION"
ROLE=llm-codebuild-role
PROJECT=llm-image-build

step "S3: bucket de código fuente ($BUCKET)"
if ! aws s3api head-bucket --bucket "$BUCKET" 2>/dev/null; then
  if [[ "$AWS_REGION" == "us-east-1" ]]; then aws s3api create-bucket --bucket "$BUCKET" >/dev/null
  else aws s3api create-bucket --bucket "$BUCKET" \
         --create-bucket-configuration LocationConstraint="$AWS_REGION" >/dev/null; fi
  aws s3api put-public-access-block --bucket "$BUCKET" --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
  aws s3api put-bucket-lifecycle-configuration --bucket "$BUCKET" --lifecycle-configuration \
    '{"Rules":[{"ID":"expire-sources","Status":"Enabled","Filter":{},"Expiration":{"Days":7}}]}'
fi

step "IAM: rol de CodeBuild ($ROLE)"
if ! aws iam get-role --role-name "$ROLE" >/dev/null 2>&1; then
  aws iam create-role --role-name "$ROLE" --assume-role-policy-document "{
    \"Version\":\"2012-10-17\",
    \"Statement\":[{\"Effect\":\"Allow\",\"Principal\":{\"Service\":\"codebuild.amazonaws.com\"},
      \"Action\":\"sts:AssumeRole\",
      \"Condition\":{\"StringEquals\":{\"aws:SourceAccount\":\"$AWS_ACCOUNT_ID\"}}}]}" >/dev/null
  NEW_ROLE=1
fi
# Mínimo privilegio: push a los dos repos, leer el código fuente, escribir logs del proyecto.
aws iam put-role-policy --role-name "$ROLE" --policy-name llm-image-build --policy-document "{
  \"Version\":\"2012-10-17\",
  \"Statement\":[
    {\"Effect\":\"Allow\",\"Action\":\"ecr:GetAuthorizationToken\",\"Resource\":\"*\"},
    {\"Effect\":\"Allow\",\"Action\":[\"ecr:BatchCheckLayerAvailability\",\"ecr:BatchGetImage\",
      \"ecr:GetDownloadUrlForLayer\",\"ecr:InitiateLayerUpload\",\"ecr:UploadLayerPart\",
      \"ecr:CompleteLayerUpload\",\"ecr:PutImage\"],
     \"Resource\":[\"arn:aws:ecr:$AWS_REGION:$AWS_ACCOUNT_ID:repository/llm-gateway\",
                   \"arn:aws:ecr:$AWS_REGION:$AWS_ACCOUNT_ID:repository/llm-inference\"]},
    {\"Effect\":\"Allow\",\"Action\":[\"s3:GetObject\",\"s3:GetObjectVersion\"],
     \"Resource\":\"arn:aws:s3:::$BUCKET/*\"},
    {\"Effect\":\"Allow\",\"Action\":[\"logs:CreateLogGroup\",\"logs:CreateLogStream\",\"logs:PutLogEvents\"],
     \"Resource\":\"arn:aws:logs:$AWS_REGION:$AWS_ACCOUNT_ID:log-group:/aws/codebuild/$PROJECT*\"}]}"
[[ -n "${NEW_ROLE:-}" ]] && { echo "  esperando propagación del rol..."; sleep 15; }
ROLE_ARN=$(aws iam get-role --role-name "$ROLE" --query Role.Arn --output text)

step "CodeBuild: proyecto $PROJECT"
# buildspec: login en ECR y build de cada imagen solo si su variable BUILD_* = 1.
read -r -d '' BUILDSPEC <<'YAML' || true
version: 0.2
env:
  variables:
    DOCKER_BUILDKIT: "1"
phases:
  pre_build:
    commands:
      - aws ecr get-login-password | docker login --username AWS --password-stdin "$REG"
  build:
    commands:
      - |
        if [ "$BUILD_GATEWAY" = "1" ]; then
          docker build -t "$REG/llm-gateway:$VERSION" gateway && docker push "$REG/llm-gateway:$VERSION"
        fi
      - |
        if [ "$BUILD_INFERENCE" = "1" ]; then
          docker build --build-arg MODELS="$MODELS" -t "$REG/llm-inference:$INFERENCE_TAG" inference \
            && docker push "$REG/llm-inference:$INFERENCE_TAG"
        fi
YAML
PROJECT_JSON=$(python3 - "$PROJECT" "$BUCKET" "$ROLE_ARN" "$BUILDSPEC" <<'PY'
import json, sys
name, bucket, role, spec = sys.argv[1:]
print(json.dumps({
  "name": name,
  "source": {"type": "S3", "location": f"{bucket}/source.zip", "buildspec": spec},
  "artifacts": {"type": "NO_ARTIFACTS"},
  # LARGE: 8 vCPU, 15 GB RAM, 128 GB de disco (suficiente para ~14 GB de modelos).
  "environment": {"type": "LINUX_CONTAINER", "computeType": "BUILD_GENERAL1_LARGE",
                  "image": "aws/codebuild/amazonlinux-x86_64-standard:5.0", "privilegedMode": True},
  "serviceRole": role,
  "timeoutInMinutes": 120,
  "logsConfig": {"cloudWatchLogs": {"status": "ENABLED", "groupName": f"/aws/codebuild/{name}"}},
}))
PY
)
if aws codebuild batch-get-projects --names "$PROJECT" --query 'projects[0].name' --output text | grep -qx "$PROJECT"; then
  aws codebuild update-project --cli-input-json "$PROJECT_JSON" >/dev/null
else
  aws codebuild create-project --cli-input-json "$PROJECT_JSON" >/dev/null
fi

step "Subiendo código fuente (gateway/ e inference/)"
SRC=$(mktemp -d)/source.zip
zip -qr "$SRC" gateway inference -x '*/.venv/*' '*/__pycache__/*' '*/.pytest_cache/*' \
  '*/.ruff_cache/*' '*.egg-info/*' '*/.env'
aws s3 cp "$SRC" "s3://$BUCKET/source.zip" --only-show-errors

step "Lanzando build (gateway=$BUILD_GATEWAY, inference=$BUILD_INFERENCE)"
BUILD_ID=$(aws codebuild start-build --project-name "$PROJECT" --query build.id --output text \
  --environment-variables-override \
    name=REG,value="$REG" name=VERSION,value="$VERSION" name=INFERENCE_TAG,value="$INFERENCE_TAG" \
    name=MODELS,value="$MODELS" name=BUILD_GATEWAY,value="$BUILD_GATEWAY" \
    name=BUILD_INFERENCE,value="$BUILD_INFERENCE")
echo "  $BUILD_ID"
echo "  Logs: https://$AWS_REGION.console.aws.amazon.com/codesuite/codebuild/projects/$PROJECT/history?region=$AWS_REGION"

while :; do
  read -r STATUS PHASE < <(aws codebuild batch-get-builds --ids "$BUILD_ID" \
    --query 'builds[0].[buildStatus,currentPhase]' --output text)
  printf '  %s  %s / %s\n' "$(date +%H:%M:%S)" "$STATUS" "$PHASE"
  [[ "$STATUS" != "IN_PROGRESS" ]] && break
  sleep 30
done

if [[ "$STATUS" != "SUCCEEDED" ]]; then
  echo "❌ Build $STATUS. Últimas líneas del log:"
  STREAM=$(aws codebuild batch-get-builds --ids "$BUILD_ID" --query 'builds[0].logs.streamName' --output text)
  aws logs get-log-events --log-group-name "/aws/codebuild/$PROJECT" --log-stream-name "$STREAM" \
    --limit 40 --query 'events[].message' --output text || true
  exit 1
fi
echo -e "\n✅ Imágenes en ECR ($REG). Siguiente: ./deploy/aws/04-deploy.sh"
echo "Nota: los tags en ECR son inmutables. Para una nueva versión cambia VERSION / INFERENCE_TAG en config.env."
