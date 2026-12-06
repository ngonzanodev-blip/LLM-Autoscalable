# §11 — Observabilidad

**Stack:** Prometheus + Grafana · rules `llm-kpis` · dashboard **LLM Autoscalable — KPIs**  
**Front:** `GET /ui/kpis` ([USER_GUIDE](USER_GUIDE.md#kpis-en-el-header))

```mermaid
flowchart LR
  GW[gateway] --> Prom
  KSM[kube-state] --> Prom
  DCGM -.-> Prom
  Prom --> Graf[Grafana LLM KPIs]
  Prom --> Alert
```

| Métrica / panel | Estado |
|-----------------|--------|
| Latencia P50/P90/P99 · tok/s · rps · errors | **Sí** |
| CPU/mem · reinicios | **Sí** |
| GPU util (DCGM) | config **Sí** · series live tras cuota |
| Alerta latencia >800 ms | **Sí** (severity info en CPU) |
| P99>60s · error ratio · GPU throttle | **Sí** |

```bash
kubectl -n monitoring port-forward svc/kube-prometheus-stack-grafana 3000:80
# login: secret kube-prometheus-stack-grafana (USER_GUIDE)
# CLI: python3 scripts/kpi_report.py
```

Grafana paso a paso: [USER_GUIDE — Ver Grafana](USER_GUIDE.md#ver-grafana-dashboard-de-kpis)
