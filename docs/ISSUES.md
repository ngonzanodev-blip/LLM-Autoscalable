# Problemas encontrados + mitigaciones

| # | Problema | Impacto | Mitigación |
|---|----------|---------|------------|
| 1 | Cuota GPU On-Demand *G and VT* = 0 (denegada) | Sin nodos GPU | Apelar case; probar Spot (`GPU_SPOT=true`) |
| 1b | Cuota **Spot** G/VT (`L-3819A6DF`) también = **0** (2026-12-05) | Spot tampoco crea `g5` | Solicitar aumento Spot o apelar On-Demand; seguir en CPU |
| 2 | `{"detail":"Not Found"}` en `/` | Confusión de usuarios | Documentar rutas `/healthz`, `/v1/*`; `/docs` deshabilitado en prod |
| 3 | `kubectl` / `curl` no en PATH del usuario | Comandos fallan en terminal | `export PATH="$HOME/.local/bin:$PATH"` |
| 4 | Pegar bloques multilínea en zsh | `parse error near )` | One-liners / JSON en una línea |
| 5 | Trivy HIGH openssl/zstd en gateway | Scan fallaba política | `apt-get upgrade` en Dockerfile runtime |
| 6 | CodeBuild `kill %1` / job control | Pull modelos fallaba | PID file + retries en `inference/Dockerfile` |
| 7 | metrics-server Helm vs addon EKS | Conflicto de instalación | Script omite Helm si ya existe deploy |
| 8 | AnalysisTemplate `count` nil | Canary analysis roto | `count: "3"` explícito |
| 9 | Imagen ECR gateway pre-router/guardrails | Patrones §3 en código pero no en nip.io | Bump `VERSION` + `03`/`04` o `make cicd` |
| 10 | Mermaid sequenceDiagram con `*` / `:` | Diagrama no renderiza | Mensajes sin asteriscos; ver PIPELINE.md |
| 11 | Latencia >> 800 ms en CPU | Alerta enunciado siempre activa | Alerta severity `info` + alerta operativa P99>60s |
| 12 | README vacío | Onboarding débil | README raíz + docs/README.md índice §12 |
| 13 | Brew/ollama ownership en Mac | Install local frágil | Binarios en `~/.local`; runtime en EKS |

Lecciones: separar plataforma (Helm) vs app (Kustomize); gates de health en deploy; evidencia bajo `docs/evidence/`.
