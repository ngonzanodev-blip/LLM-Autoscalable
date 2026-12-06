# Resultados de pruebas

## Unit / API (gateway)

```bash
cd gateway && .venv/bin/pytest -q
```

Última corrida relevante: **22 passed** (router, guardrails, API).

## Trivy (vulnerabilidades)

| Imagen | Evidencia | HIGH/CRITICAL unfixed |
|--------|-----------|------------------------|
| llm-gateway:local | [evidence/trivy-llm-gateway_local-20261205-1808.txt](evidence/trivy-llm-gateway_local-20261205-1808.txt) | **0** |

## Loadtest (API EKS CPU)

| Archivo | Hallazgos |
|---------|-----------|
| [loadtest-aws-cpu-20261205-1745.json](evidence/loadtest-aws-cpu-20261205-1745.json) | Stages 1→2→4; 15/15 ok; **0×429**; latencias altas (CPU) |
| [kpi-report-aws-cpu-20261205-1749.txt](evidence/kpi-report-aws-cpu-20261205-1749.txt) | ~0.2 tok/s/pod; P50~27s; cluster **0.48 USD/h**; GPU 0 |

## Pipeline E2E

| Archivo | Resultado |
|---------|-----------|
| [pipeline-e2e-20261205-1840.txt](evidence/pipeline-e2e-20261205-1840.txt) | Ingress→Gateway→Ollama→Client OK (`Hola, ¿cómo?`) |

## Health

```bash
curl -sk https://llm.3.12.10.204.nip.io/healthz
# {"status":"ok","version":"1.0.0"}
```

## K6

`scripts/k6-smoke.js` — `make k6` (requiere binario k6).
