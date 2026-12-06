# Guía de Usuario — LLM Autoscalable

API OpenAI-compatible (Llama, Gemma, Mistral, Qwen) con **UI web de chat**.

---

## Inicio rápido

Para chatear **ya** (sin GPU ni API key). Orden: **1) backend → 2) web**.

### 1) Backend (Ollama)

```bash
# Instalar si hace falta: https://ollama.com/download  o  brew install ollama
ollama serve
```

Si ves `Error: listen tcp 127.0.0.1:11434: bind: address already in use`, **Ollama ya está corriendo** — no hace falta volver a lanzar `serve`. Sigue con el `pull` (si falta el modelo) y el paso 2.

En **otra terminal** (o la misma, si `serve` ya estaba activo):

```bash
ollama pull llama3.2
# opcional: ollama pull gemma3:4b && ollama pull mistral && ollama pull qwen2.5:7b
```

Si arrancaste `ollama serve` tú, déjalo corriendo en su terminal.
### 2) Web (gateway + UI)

```bash
cd /ruta/a/LLM-Autoscalable

# Primera vez
make install

# Arrancar la web (deja esta terminal abierta)
make run
```

### 3) Usar el chat

1. Abre **http://localhost:8000/**  
2. Destino: **Local** (no pide API key)  
3. Escribe un mensaje → **Enviar**  
4. Parar: `Ctrl+C` en las terminales de `make run` y `ollama serve`  

> **AWS** en la UI está bloqueado hasta cuota GPU; usa **Local** mientras tanto.

Detalle de más opciones ↓

---

## Cómo correr la web (otras opciones)

### Opción A — UI local apuntando a EKS

Sirve la interfaz en tu Mac; el chat iría a la API en la nube (hoy bloqueado en la UI hasta cuota GPU).

```bash
cd /ruta/a/LLM-Autoscalable
make install
make run
```

Abre **http://localhost:8000/** → destino **AWS** (cuando esté habilitado) y pega la API key:

```bash
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
export AWS_PROFILE=dev AWS_REGION=us-east-2

aws secretsmanager get-secret-value --secret-id llm-gateway/api-keys \
  --query SecretString --output text \
  | python3 -c "import json,sys; print(json.load(sys.stdin)[0])"
```

Deja `make run` abierto. Parar: `Ctrl+C`.

### Opción B — Todo en la nube (EKS)

Cuando la imagen del gateway ya incluya la UI (tras rebuild):

1. Abre **https://llm.3.12.10.204.nip.io/** (o `/ui`)
2. **Base URL** déjala como está (mismo host)
3. Pega la **API key** y chatea

Si al abrir `/` ves `{"detail":"Not Found"}`, la imagen en EKS es antigua: usa la **Opción A**, o pide al admin un redeploy (`VERSION` nueva + `03`/`04`).

### Opción C — UI + Ollama solo en tu Mac

```bash
# Terminal 1: motor de inferencia local
ollama serve
ollama pull llama3.2

# Terminal 2: web
cd /ruta/a/LLM-Autoscalable
cp gateway/.env.example gateway/.env   # primera vez; API keys vacías = sin auth
make install
make run
```

Abre http://localhost:8000/ — Base URL `http://localhost:8000`, API key vacía (si no configuraste `LLM_API_KEYS`).

---

## Uso de la UI

| Campo | Qué poner |
|-------|-----------|
| **Destino** | **Local** (chat libre) o **AWS (EKS)** — en AWS el chat está **bloqueado** hasta cuota GPU |
| **Cómputo** | **CPU** / **GPU** (GPU solo cuando `LLM_GPU_ENABLED=true`) |
| Base URL | Se completa al elegir destino; editable |
| API key | Solo visible en **AWS**; en Local se oculta |

Con **AWS** y cuota pendiente no puedes enviar mensajes (campos deshabilitados). Cuando el admin active `ENABLE_GPU=true` tras la cuota, `/ui/config` marca `gpu_enabled` y el chat en AWS se libera.
| Modelo | `llama3.2`, `gemma3:4b`, `mistral`, `qwen2.5:7b` o `auto` |
| Max tokens | Límite de respuesta (p. ej. 256) |

El front ya está preparado para GPU: consulta `/ui/config` (`gpu_enabled`). Cuando el admin active GPU en el cluster, el selector **GPU** se habilita solo.

Botones: **Cargar modelos** (lista desde `/v1/models`), **Limpiar chat**, **Enviar** (streaming).

### KPIs en el header

La UI muestra en vivo (endpoint `GET /ui/kpis` del Base URL activo):

| KPI | Significado |
|-----|-------------|
| Latencia P50 / P90 / P99 | Percentiles de duración de request en ese gateway |
| Tokens / s | Velocidad media de generación |
| Throughput | Requests por segundo (desde que arrancó el proceso) |
| Errores | Conteo y ratio de fallos |
| Costo / h | Estimado configurado (`LLM_COST_USD_PER_HOUR`; en EKS ~0.48 CPU) |

Los valores son del **gateway al que apunta Base URL** (Local = tu `make run`; AWS = pods en EKS, tras redeploy con esta UI). Se refrescan cada 5 s y tras cada chat. **Limpiar chat** también reinicia la ventana de KPIs (`POST /ui/kpis/reset`).

---

## API (sin UI)

**Base URL EKS:** `https://llm.3.12.10.204.nip.io`

| Método | Ruta | Auth | Descripción |
|--------|------|------|-------------|
| GET | `/` o `/ui` | No | Chat web |
| GET | `/ui/config` | No | GPU, URL pública, auth |
| GET | `/ui/kpis` | No | P50/P90/P99, tok/s, throughput, errores, $/h |
| GET | `/healthz` | No | Liveness |
| GET | `/readyz` | No | Readiness |
| GET | `/v1/models` | Sí* | Lista modelos |
| POST | `/v1/chat/completions` | Sí* | Chat |

\* En local sin `LLM_API_KEYS`, la auth puede ir deshabilitada.

```bash
curl -sk https://llm.3.12.10.204.nip.io/healthz

curl -sk https://llm.3.12.10.204.nip.io/v1/chat/completions \
  -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d '{"model":"llama3.2","messages":[{"role":"user","content":"hola"}],"max_tokens":64}'
```

---

## Modelos

| id | Uso típico |
|----|------------|
| `llama3.2` | Default, prompts cortos |
| `gemma3:4b` | Alternativa small |
| `mistral` | 7B |
| `qwen2.5:7b` | Prompts más exigentes |
| `auto` | Router small→large (si la versión desplegada lo soporta) |

Aliases: `llama3`, `gemma`, `mistral`, `qwen`.

---

## Ver Grafana (dashboard de KPIs)

Grafana no está público: se abre con **port-forward** desde tu Mac (hace falta `kubectl` y acceso al cluster EKS).

### 1) Túnel

```bash
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
export AWS_PROFILE=dev AWS_REGION=us-east-2

# Deja esta terminal abierta
kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 3000:80
```

Abre en el navegador: **http://127.0.0.1:3000/login**

### 2) Usuario y contraseña

```bash
# Usuario (casi siempre "admin")
kubectl -n monitoring get secret kube-prometheus-stack-grafana \
  -o jsonpath='{.data.admin-user}' | base64 -d; echo

# Contraseña (no uses "prom-operator"; sale del secret)
kubectl -n monitoring get secret kube-prometheus-stack-grafana \
  -o jsonpath='{.data.admin-password}' | base64 -d; echo
```

### 3) Dashboard del proyecto

Tras entrar: **☰ → Dashboards** → busca **LLM Autoscalable — KPIs**.

Ahí están latencia P50/P90/P99, tokens/s, requests/s, errores. Los paneles de GPU pueden ir vacíos hasta que haya DCGM (cuota GPU).

Detalle técnico (Prometheus, alertas): [OBSERVABILITY.md](OBSERVABILITY.md).

---

## Errores frecuentes

| Situación | Qué hacer |
|-----------|-----------|
| `command not found: make` / venv | `make install` desde la raíz del repo |
| Puerto 8000 ocupado | Cambia puerto: `cd gateway && .venv/bin/uvicorn app.main:app --port 8001` |
| API “no reachable” en la UI | Revisa Base URL; en EKS prueba `/healthz` |
| 401 | API key incorrecta o vacía en EKS |
| 429 | Saturación; espera y reintenta |
| `/` → `Not Found` en nip.io | Imagen antigua → Opción A o redeploy |
| Grafana: no entra / password incorrecta | Saca la pass del secret (arriba); no uses `prom-operator` |
| Grafana: página no carga | Revisa que el `port-forward` siga activo; URL `http://127.0.0.1:3000` |
