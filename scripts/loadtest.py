#!/usr/bin/env python3
"""Prueba de carga VARIABLE contra la API LLM (OpenAI-compatible) y reporte de KPIs.

Genera etapas de concurrencia distinta (rampa subida/bajada) para provocar el autoscaling
y mide, desde el cliente:
  - Throughput (req/s) y Tokens/s
  - Latencia P50 / P90 / P99 y tiempo al primer token (TTFT)
  - Errores y rechazos 429 (backpressure)

Uso:
  gateway/.venv/bin/python scripts/loadtest.py --url http://localhost:8000 \
      --models llama3,gemma,mistral,qwen --stages "30s:1,60s:4,60s:8,30s:1"

Requiere httpx (ya instalado en gateway/.venv).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import statistics
import time
from dataclasses import asdict, dataclass, field

import httpx

PROMPTS = [
    "Explica qué es Kubernetes en tres frases.",
    "Dame tres ventajas de usar modelos LLM open-source.",
    "Resume en dos frases qué es el autoscaling horizontal.",
    "Escribe un haiku sobre las GPUs.",
    "¿Qué diferencia hay entre latencia P50 y P99?",
]


@dataclass
class Sample:
    stage: int
    model: str
    status: int
    latency: float
    ttft: float | None
    completion_tokens: int


@dataclass
class Stats:
    requests: int = 0
    ok: int = 0
    rejected_429: int = 0
    errors: int = 0
    duration_s: float = 0.0
    throughput_rps: float = 0.0
    tokens_per_s: float = 0.0
    latency_p50: float | None = None
    latency_p90: float | None = None
    latency_p99: float | None = None
    ttft_p50: float | None = None
    ttft_p90: float | None = None
    ttft_p99: float | None = None
    by_model: dict = field(default_factory=dict)


def pct(values: list[float], q: float) -> float | None:
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    return statistics.quantiles(values, n=100, method="inclusive")[int(q * 100) - 1]


def summarize(samples: list[Sample], duration: float) -> Stats:
    ok = [s for s in samples if s.status == 200]
    lat = sorted(s.latency for s in ok)
    ttft = sorted(s.ttft for s in ok if s.ttft is not None)
    tokens = sum(s.completion_tokens for s in ok)
    st = Stats(
        requests=len(samples),
        ok=len(ok),
        rejected_429=sum(1 for s in samples if s.status == 429),
        errors=sum(1 for s in samples if s.status not in (200, 429)),
        duration_s=round(duration, 1),
        throughput_rps=round(len(ok) / duration, 3) if duration else 0,
        tokens_per_s=round(tokens / duration, 1) if duration else 0,
        latency_p50=pct(lat, 0.50),
        latency_p90=pct(lat, 0.90),
        latency_p99=pct(lat, 0.99),
        ttft_p50=pct(ttft, 0.50),
        ttft_p90=pct(ttft, 0.90),
        ttft_p99=pct(ttft, 0.99),
    )
    for m in sorted({s.model for s in ok}):
        ms = [s for s in ok if s.model == m]
        gen = [s.completion_tokens / (s.latency - (s.ttft or 0)) for s in ms
               if s.completion_tokens and s.latency > (s.ttft or 0)]
        st.by_model[m] = {
            "requests": len(ms),
            "latency_p50": pct(sorted(s.latency for s in ms), 0.5),
            "latency_p99": pct(sorted(s.latency for s in ms), 0.99),
            "gen_tokens_per_s_p50": round(statistics.median(gen), 1) if gen else None,
        }
    return st


async def one_request(client: httpx.AsyncClient, args, model: str, stage: int) -> Sample:
    body = {
        "model": model,
        "messages": [{"role": "user", "content": random.choice(PROMPTS)}],
        "max_tokens": args.max_tokens,
        "stream": True,
    }
    start = time.perf_counter()
    ttft = None
    tokens = 0
    try:
        async with client.stream("POST", "/v1/chat/completions", json=body) as r:
            if r.status_code != 200:
                await r.aread()
                return Sample(stage, model, r.status_code, time.perf_counter() - start, None, 0)
            async for line in r.aiter_lines():
                if not line.startswith("data:") or line.endswith("[DONE]"):
                    continue
                chunk = json.loads(line[5:])
                if "error" in chunk:
                    return Sample(stage, model, 502, time.perf_counter() - start, ttft, 0)
                delta = chunk["choices"][0]["delta"].get("content")
                if delta and ttft is None:
                    ttft = time.perf_counter() - start
                if usage := chunk.get("usage"):
                    tokens = usage.get("completion_tokens", 0)
        return Sample(stage, model, 200, time.perf_counter() - start, ttft, tokens)
    except httpx.HTTPError:
        return Sample(stage, model, 599, time.perf_counter() - start, ttft, 0)


async def run(args) -> dict:
    stages = []
    for part in args.stages.split(","):
        dur, conc = part.split(":")
        stages.append((float(dur.rstrip("s")), int(conc)))
    models = args.models.split(",")
    headers = {"Authorization": f"Bearer {args.api_key}"} if args.api_key else {}
    samples: list[Sample] = []
    report = {"stages": [], "config": vars(args)}

    async with httpx.AsyncClient(
        base_url=args.url, headers=headers, timeout=httpx.Timeout(args.timeout, connect=10),
        verify=not args.insecure,
    ) as client:
        t0 = time.perf_counter()
        for idx, (duration, concurrency) in enumerate(stages, 1):
            stage_end = time.perf_counter() + duration
            stage_samples: list[Sample] = []
            print(f"▶ Etapa {idx}: {concurrency} usuarios concurrentes durante {duration:.0f}s")

            async def worker(w: int, stage_end=stage_end, idx=idx, stage_samples=stage_samples):
                i = w
                while time.perf_counter() < stage_end:
                    s = await one_request(client, args, models[i % len(models)], idx)
                    stage_samples.append(s)
                    i += 1

            st0 = time.perf_counter()
            await asyncio.gather(*(worker(w) for w in range(concurrency)))
            stats = summarize(stage_samples, time.perf_counter() - st0)
            samples += stage_samples
            report["stages"].append({"stage": idx, "concurrency": concurrency, **asdict(stats)})
            print(f"  {stats.ok}/{stats.requests} ok · {stats.throughput_rps} req/s · "
                  f"{stats.tokens_per_s} tok/s · P50 {fmt(stats.latency_p50)} · "
                  f"P99 {fmt(stats.latency_p99)} · 429: {stats.rejected_429}")
        report["total"] = asdict(summarize(samples, time.perf_counter() - t0))
    return report


def fmt(v: float | None) -> str:
    return "-" if v is None else f"{v:.2f}s"


def print_report(rep: dict) -> None:
    t = rep["total"]
    print("\n" + "=" * 64)
    print(" KPIs (medidos desde el cliente)")
    print("=" * 64)
    rows = [
        ("Peticiones ok / total", (f"{t['ok']} / {t['requests']}  (429: {t['rejected_429']}, "
                                  f"errores: {t['errors']})")),
        ("Throughput", f"{t['throughput_rps']} req/s"),
        ("Tokens/s servidos (total)", f"{t['tokens_per_s']} tok/s"),
        ("Latencia P50 / P90 / P99", (f"{fmt(t['latency_p50'])} / {fmt(t['latency_p90'])} / "
                                     f"{fmt(t['latency_p99'])}")),
        ("TTFT P50 / P90 / P99", (f"{fmt(t['ttft_p50'])} / {fmt(t['ttft_p90'])} / "
                                 f"{fmt(t['ttft_p99'])}")),
    ]
    for k, v in rows:
        print(f" {k:<28} {v}")
    print("\n Por modelo:")
    print(f"  {'modelo':<14}{'req':>5}{'P50':>9}{'P99':>9}{'gen tok/s':>11}")
    for m, d in t["by_model"].items():
        gen = d["gen_tokens_per_s_p50"]
        print(f"  {m:<14}{d['requests']:>5}{fmt(d['latency_p50']):>9}{fmt(d['latency_p99']):>9}"
              f"{(gen if gen is not None else '-'):>11}")
    print("\n GPU Utilization, Tokens/s por pod y Costo/hora: ver scripts/kpi_report.py (Prometheus).")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--api-key", default=None)
    p.add_argument("--models", default="llama3,gemma,mistral,qwen")
    p.add_argument("--stages", default="20s:1,40s:4,40s:8,20s:1",
                   help="duración:concurrencia separados por coma (carga variable)")
    p.add_argument("--max-tokens", type=int, default=128)
    p.add_argument("--timeout", type=float, default=300)
    p.add_argument("--insecure", action="store_true", help="no verificar TLS")
    p.add_argument("--json", help="guardar el reporte en un archivo JSON")
    args = p.parse_args()
    rep = asyncio.run(run(args))
    print_report(rep)
    if args.json:
        with open(args.json, "w") as f:
            json.dump(rep, f, indent=2, ensure_ascii=False)
        print(f"\nReporte guardado en {args.json}")


if __name__ == "__main__":
    main()
