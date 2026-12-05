# Imagen de inferencia: Ollama + modelos open-source YA INCLUIDOS en la imagen.
#
# ¿Por qué incluir los modelos en la imagen y no descargarlos al arrancar?
#  - Scale-up rápido: un pod nuevo no descarga GBs de internet (el nodo cachea la imagen).
#  - Inmutable y versionado: imagen = (motor + modelos). Un canary de modelos es un tag nuevo.
#  - Sin dependencia de registry.ollama.ai en runtime.
#
# Modelos por defecto (≈14 GB de pesos Q4; caben juntos en una GPU de 24 GB):
#   llama3.2 (Llama 3, 3B) · gemma3:4b (Gemma 3) · mistral (7B) · qwen2.5:7b (Qwen 2.5)
#
# Build:  docker build -t <registry>/llm-inference:multi-v1 inference/
#         docker build --build-arg MODELS="llama3.2" -t <registry>/llm-inference:llama3.2-v1 inference/
ARG OLLAMA_VERSION=0.33.3
FROM ollama/ollama:${OLLAMA_VERSION}

ARG MODELS="llama3.2 gemma3:4b mistral qwen2.5:7b"
ARG DEFAULT_MODEL=llama3.2
ENV OLLAMA_MODELS=/models \
    OLLAMA_HOST=0.0.0.0:11434 \
    LLM_MODEL=${DEFAULT_MODEL} \
    LLM_WARMUP_MODELS="${MODELS}" \
    HOME=/tmp

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Descarga los modelos durante el build (necesita el servidor levantado temporalmente).
RUN ollama serve >/tmp/serve.log 2>&1 & \
    for i in $(seq 1 30); do curl -sf localhost:11434/api/tags >/dev/null && break; sleep 1; done \
    && for m in ${MODELS}; do echo "pull $m" && ollama pull "$m" || exit 1; done \
    && kill %1 \
    && chmod -R a+rX /models

COPY warmup.sh /usr/local/bin/warmup.sh
RUN chmod +x /usr/local/bin/warmup.sh

EXPOSE 11434
ENTRYPOINT ["/bin/ollama"]
CMD ["serve"]
