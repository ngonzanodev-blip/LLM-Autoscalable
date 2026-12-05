REGISTRY ?= ghcr.io/your-org
VERSION  ?= 1.0.0
MODELS   ?= llama3.2 gemma3:4b mistral qwen2.5:7b
INFERENCE_TAG ?= multi-v1
ENV      ?= dev

GW := gateway
VENV := $(GW)/.venv

.PHONY: help install run test lint fmt build-gateway build-inference build platform deploy render canary-status promote abort

help: ## Lista los comandos
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  \033[36m%-16s\033[0m %s\n",$$1,$$2}'

# ---------- Desarrollo local ----------
install: ## Crea venv e instala dependencias
	python3 -m venv $(VENV) && $(VENV)/bin/pip install -e "$(GW)[dev]"

run: ## Levanta el gateway contra el Ollama local (requiere `ollama serve`)
	cd $(GW) && .venv/bin/uvicorn app.main:app --reload --port 8000

test: ## Ejecuta tests
	cd $(GW) && .venv/bin/pytest -q

lint: ## Lint + formato
	cd $(GW) && .venv/bin/ruff check . && .venv/bin/ruff format --check .

fmt:
	cd $(GW) && .venv/bin/ruff format . && .venv/bin/ruff check --fix .

# ---------- Imágenes ----------
build-gateway: ## Construye la imagen del gateway
	docker build -t $(REGISTRY)/llm-gateway:$(VERSION) $(GW)

build-inference: ## Imagen de inferencia con los modelos incluidos (MODELS="...")
	docker build --build-arg MODELS="$(MODELS)" -t $(REGISTRY)/llm-inference:$(INFERENCE_TAG) inference

build: build-gateway build-inference

# ---------- Kubernetes ----------
platform: ## Instala GPU Operator, Prometheus, adapter, VPA, Argo Rollouts, ingress
	./deploy/platform/install.sh

render: ## Renderiza los manifiestos del entorno (ENV=dev|prod)
	kubectl kustomize deploy/k8s/overlays/$(ENV)

deploy: ## Aplica los manifiestos del entorno (ENV=dev|prod)
	kubectl apply -k deploy/k8s/overlays/$(ENV)

canary-status: ## Estado del canary del gateway
	kubectl argo rollouts get rollout llm-gateway -n $(if $(filter dev,$(ENV)),llm-dev,llm) --watch

promote: ## Promueve el canary manualmente
	kubectl argo rollouts promote llm-gateway -n $(if $(filter dev,$(ENV)),llm-dev,llm)

abort: ## Aborta el canary y vuelve al stable
	kubectl argo rollouts abort llm-gateway -n $(if $(filter dev,$(ENV)),llm-dev,llm)
