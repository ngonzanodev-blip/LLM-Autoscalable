#!/usr/bin/env python3
"""Reporte de KPIs desde Prometheus (recording rules llm:*).

  kubectl -n monitoring port-forward svc/kube-prometheus-stack-prometheus 9090 &
  python3 scripts/kpi_report.py --namespace llm

Solo usa la librería estándar de Python.
"""

import argparse
import json
import math
import urllib.parse
import urllib.request


def query(base: str, expr: str) -> list[dict]:
    url = f"{base}/api/v1/query?" + urllib.parse.urlencode({"query": expr})
    with urllib.request.urlopen(url, timeout=10) as r:
        data = json.load(r)
    if data.get("status") != "success":
        raise RuntimeError(data)
    return data["data"]["result"]


def scalar(base: str, expr: str) -> float | None:
    res = query(base, expr)
    if not res:
        return None
    v = float(res[0]["value"][1])
    return None if math.isnan(v) else v


def fmt(v: float | None, unit: str = "", nd: int = 2) -> str:
    return "sin datos" if v is None else f"{v:.{nd}f}{unit}"


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--prometheus", default="http://localhost:9090")
    p.add_argument("--namespace", default="llm")
    a = p.parse_args()
    b, ns = a.prometheus.rstrip("/"), a.namespace
    sel = f'namespace="{ns}"'

    ttft50 = scalar(b, f'llm:time_to_first_token_seconds{{{sel},quantile="0.5"}}')
    ttft99 = scalar(b, f'llm:time_to_first_token_seconds{{{sel},quantile="0.99"}}')
    kpis = [
        ("Tokens/s por pod de inferencia",
         fmt(scalar(b, f"llm:tokens_per_second:per_inference_pod{{{sel}}}"), " tok/s", 1)),
        ("Tokens/s total servido", fmt(scalar(b, f"llm:tokens_per_second{{{sel}}}"), " tok/s", 1)),
        ("Réplicas de inferencia listas", fmt(scalar(b, f"llm:inference_ready_pods{{{sel}}}"), "", 0)),
        ("Latencia P50", fmt(scalar(b, f'llm:request_latency_seconds{{{sel},quantile="0.5"}}'), " s")),
        ("Latencia P90", fmt(scalar(b, f'llm:request_latency_seconds{{{sel},quantile="0.9"}}'), " s")),
        ("Latencia P99", fmt(scalar(b, f'llm:request_latency_seconds{{{sel},quantile="0.99"}}'), " s")),
        ("TTFT P50 / P99", f"{fmt(ttft50, ' s')} / {fmt(ttft99, ' s')}"),
        ("GPU Utilization (promedio)", fmt(scalar(b, f"llm:gpu_utilization:avg{{{sel}}}"), " %", 1)),
        ("Throughput", fmt(scalar(b, f"llm:throughput_rps{{{sel}}}"), " req/s", 3)),
        ("Ratio de error", fmt(scalar(b, f"llm:error_ratio{{{sel}}}"), "", 4)),
        ("Ratio de rechazo (429)", fmt(scalar(b, f"llm:rejected_ratio{{{sel}}}"), "", 4)),
        ("Nodos GPU", fmt(scalar(b, "llm:gpu_nodes:count"), "", 0)),
        ("Costo GPU nodes / hora", fmt(scalar(b, "llm:gpu_nodes_cost_usd_per_hour"), " USD/h")),
        ("Costo clúster total / hora", fmt(scalar(b, "llm:cluster_cost_usd_per_hour"), " USD/h")),
        ("Costo por 1M tokens", fmt(scalar(b, "llm:cost_per_million_tokens_usd"), " USD")),
    ]
    print(f"\n KPIs — namespace {ns}  ({b})\n " + "-" * 56)
    for k, v in kpis:
        print(f" {k:<32} {v}")

    print("\n Por modelo:")
    tps = {r["metric"]["model"]: float(r["value"][1])
           for r in query(b, f"llm:generation_tokens_per_second:p50{{{sel}}}")}
    p99 = {r["metric"]["model"]: float(r["value"][1])
           for r in query(b, f'llm:request_latency_seconds:by_model{{{sel},quantile="0.99"}}')}
    rps = {r["metric"]["model"]: float(r["value"][1])
           for r in query(b, f"llm:throughput_rps:by_model{{{sel}}}")}
    print(f"  {'modelo':<14}{'req/s':>8}{'P99 (s)':>10}{'gen tok/s':>11}")
    for m in sorted(set(tps) | set(p99) | set(rps)):
        print(f"  {m:<14}{rps.get(m, 0):>8.3f}{p99.get(m, float('nan')):>10.2f}"
              f"{tps.get(m, float('nan')):>11.1f}")

    print("\n Por pod de inferencia (GPU %):")
    for r in query(b, f"llm:gpu_utilization:by_pod{{{sel}}}"):
        print(f"  {r['metric']['pod']:<40} {float(r['value'][1]):.1f} %")


if __name__ == "__main__":
    main()
