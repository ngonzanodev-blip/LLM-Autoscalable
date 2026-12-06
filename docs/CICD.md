# §9 — CI/CD

**App:** Kustomize · **Plataforma:** Helm · Orquestador: [`scripts/ci-pipeline.sh`](../scripts/ci-pipeline.sh)

```mermaid
flowchart LR
  SRC[gateway + inference] --> CB[CodeBuild]
  CB --> ECR
  ECR --> KU[kubectl apply -k]
  KU --> AR[Argo canary]
  AR --> HC[healthz]
  HC --> LT[loadtest / k6]
```

| Requisito | Estado |
|-----------|--------|
| Build Dockerfiles → ECR | **Sí** (`03-build-push.sh`) |
| Deploy + canary | **Sí** (Argo + AnalysisTemplate) |
| Health gates | **Sí** (`04-deploy.sh`) |
| Load tests | **Sí** (`loadtest.py` · `k6-smoke.js`) |

```bash
./scripts/ci-pipeline.sh              # completo
./scripts/ci-pipeline.sh --skip-build # solo deploy
LOADTEST=1 ./scripts/ci-pipeline.sh --skip-build
```

Evidence: `evidence/loadtest-aws-cpu-*.json` · `evidence/pipeline-e2e-*.txt`
