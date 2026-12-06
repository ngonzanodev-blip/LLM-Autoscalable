# syntax=docker/dockerfile:1.7
# Imagen de inferencia: Ollama (GPU-enabled) + modelos open-source EN LA IMAGEN.
#
# Cumple §4 Contenerización:
#  - Multi-stage (pull de modelos separado del runtime)
#  - Base GPU-ready: ollama/ollama (NVIDIA CUDA en nodos g5)
#  - Non-root: USER 1000 (alineado con securityContext del Rollout)
#
# Modelos (~14 GB Q4; caben en A10G 24 GB):
#   llama3.2 · gemma3:4b · mistral · qwen2.5:7b
#
# Build:  docker build --build-arg MODELS="llama3.2 gemma3:4b mistral qwen2.5:7b" \
#           -t <registry>/llm-inference:multi-v1 inference/

ARG OLLAMA_VERSION=0.33.3

# ---------- stage pull: descarga modelos (capa cacheable) ----------
FROM ollama/ollama:${OLLAMA_VERSION} AS pull
ARG MODELS="llama3.2 gemma3:4b mistral qwen2.5:7b"
ENV OLLAMA_MODELS=/models \
    OLLAMA_HOST=0.0.0.0:11434 \
    HOME=/tmp

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

# Reintentos: CodeBuild a veces falla en "verifying sha256 digest".
# PID file (no `kill %1`): /bin/sh en Docker no tiene job control fiable.
RUN ollama serve >/tmp/serve.log 2>&1 & echo $! >/tmp/ollama.pid \
    && for i in $(seq 1 60); do curl -sf localhost:11434/api/tags >/dev/null && break; sleep 1; done \
    && for m in ${MODELS}; do \
         echo "pull $m"; \
         ok=0; \
         for attempt in 1 2 3 4 5; do \
           if ollama pull "$m"; then ok=1; break; fi; \
           echo "pull $m failed (attempt $attempt), retrying in 20s..."; \
           sleep 20; \
         done; \
         [ "$ok" = 1 ] || { echo "pull $m failed after retries"; cat /tmp/serve.log; exit 1; }; \
       done \
    && kill "$(cat /tmp/ollama.pid)" 2>/dev/null || true \
    && wait "$(cat /tmp/ollama.pid)" 2>/dev/null || true \
    && chmod -R a+rX /models

# ---------- stage runtime: imagen final, sin logs de pull, non-root ----------
FROM ollama/ollama:${OLLAMA_VERSION}
ARG MODELS="llama3.2 gemma3:4b mistral qwen2.5:7b"
ARG DEFAULT_MODEL=llama3.2
ENV OLLAMA_MODELS=/models \
    OLLAMA_HOST=0.0.0.0:11434 \
    LLM_MODEL=${DEFAULT_MODEL} \
    LLM_WARMUP_MODELS="${MODELS}" \
    HOME=/tmp

COPY --from=pull /models /models
COPY warmup.sh /usr/local/bin/warmup.sh
RUN chmod +x /usr/local/bin/warmup.sh \
    && chmod -R a+rX /models \
    && chown -R 1000:1000 /models

# UID 1000 = securityContext.runAsUser del Rollout llm-inference.
USER 1000
EXPOSE 11434
ENTRYPOINT ["/bin/ollama"]
CMD ["serve"]
