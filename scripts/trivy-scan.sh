#!/usr/bin/env bash
# Análisis de vulnerabilidades (Trivy) — requisito §4 Contenerización.
# Uso:
#   ./scripts/trivy-scan.sh                         # escanea imágenes locales por defecto
#   ./scripts/trivy-scan.sh ghcr.io/org/llm-gateway:1.0.0
#   IMAGE=... ./scripts/trivy-scan.sh
set -euo pipefail
cd "$(dirname "$0")/.."

TRIVY="${TRIVY:-trivy}"
OUT_DIR="${OUT_DIR:-docs/evidence}"
mkdir -p "$OUT_DIR"
STAMP=$(date +%Y%m%d-%H%M)

if ! command -v "$TRIVY" >/dev/null 2>&1; then
  echo "Trivy no está en PATH. Instálalo o exporta TRIVY=/ruta/a/trivy" >&2
  exit 1
fi

scan_one() {
  local image=$1
  local safe
  safe=$(echo "$image" | tr '/:' '__')
  local out="$OUT_DIR/trivy-${safe}-${STAMP}.txt"
  echo "==> Trivy: $image"
  "$TRIVY" image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 0 \
    --format table -o "$out" "$image"
  echo "    reporte: $out"
  # Resumen corto en stdout
  "$TRIVY" image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 0 \
    --format table "$image" | tail -n 30 || true
}

if [[ $# -gt 0 ]]; then
  for img in "$@"; do scan_one "$img"; done
else
  # Defaults del proyecto
  scan_one "${GATEWAY_IMAGE:-llm-gateway:local}"
  if docker image inspect "${INFERENCE_IMAGE:-llm-inference:local}" >/dev/null 2>&1; then
    scan_one "${INFERENCE_IMAGE:-llm-inference:local}"
  else
    echo "(omitido llm-inference:local — no existe localmente; pásala como argumento o scan desde ECR)"
  fi
fi

echo -e "\n✅ Escaneos en $OUT_DIR/trivy-*-${STAMP}.txt"
