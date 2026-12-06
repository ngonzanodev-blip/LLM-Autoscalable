/**
 * Smoke / carga ligera compatible con el requisito Locust/K6 del §9.
 * Uso:
 *   k6 run -e BASE_URL=https://llm.3.12.10.204.nip.io -e API_KEY=$KEY scripts/k6-smoke.js
 *
 * Para rampas pesadas y KPIs P50/P99 usa scripts/loadtest.py (asyncio, ya evidenciado).
 */
import http from "k6/http";
import { check, sleep } from "k6";

export const options = {
  stages: [
    { duration: "20s", target: 1 },
    { duration: "30s", target: 2 },
    { duration: "20s", target: 0 },
  ],
  thresholds: {
    http_req_failed: ["rate<0.1"],
  },
};

const BASE = __ENV.BASE_URL || "http://localhost:8000";
const KEY = __ENV.API_KEY || "";

export default function () {
  const res = http.post(
    `${BASE}/v1/chat/completions`,
    JSON.stringify({
      model: "llama3.2",
      messages: [{ role: "user", content: "di hola en una frase" }],
      max_tokens: 32,
    }),
    {
      headers: {
        "Content-Type": "application/json",
        ...(KEY ? { Authorization: `Bearer ${KEY}` } : {}),
      },
      timeout: "180s",
    }
  );
  check(res, {
    "status 200": (r) => r.status === 200,
    "has choices": (r) => {
      try {
        return Array.isArray(JSON.parse(r.body).choices);
      } catch (_) {
        return false;
      }
    },
  });
  sleep(1);
}
