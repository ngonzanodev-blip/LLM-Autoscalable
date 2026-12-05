#!/bin/sh
# Carga los modelos en memoria de la GPU y los mantiene residentes (keep_alive=-1).
# Se usa como startupProbe: el pod solo pasa a Ready cuando los modelos YA están en VRAM,
# así el HPA no envía tráfico a réplicas "frías" durante el scale-up.
#   LLM_WARMUP_MODELS: lista separada por espacios (por defecto, el modelo principal).
set -e
curl -sf --max-time 5 "http://localhost:11434/api/tags" >/dev/null
for m in ${LLM_WARMUP_MODELS:-$LLM_MODEL}; do
  curl -sf --max-time 300 "http://localhost:11434/api/generate" \
    -d "{\"model\":\"${m}\",\"keep_alive\":-1}" >/dev/null
done
