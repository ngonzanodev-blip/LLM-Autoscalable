import json

from app.core.limiter import ConcurrencyLimiter

MSG = {"messages": [{"role": "user", "content": "hola"}]}


def test_liveness(client):
    assert client.get("/healthz").json()["status"] == "ok"


def test_chat_ui_served(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "text/html" in r.headers.get("content-type", "")
    assert "LLM Autoscalable" in r.text
    assert client.get("/ui").status_code == 200


def test_ui_config_exposes_gpu_flag(make_client):
    with make_client(gpu_enabled=False) as c:
        j = c.get("/ui/config").json()
        assert j["gpu_enabled"] is False
        assert j["gpu_status"] == "pending_quota"
    with make_client(gpu_enabled=True, public_api_url="https://example.nip.io") as c:
        j = c.get("/ui/config").json()
        assert j["gpu_enabled"] is True
        assert j["gpu_status"] == "ready"
        assert j["public_api_url"] == "https://example.nip.io"


def test_ui_kpis_after_request(make_client):
    with make_client(cost_usd_per_hour=0.48) as c:
        assert c.post("/v1/chat/completions", json=MSG).status_code == 200
        k = c.get("/ui/kpis").json()
        assert k["requests_total"] >= 1
        assert k["latency_p50_s"] is not None
        assert k["latency_p90_s"] is not None
        assert k["latency_p99_s"] is not None
        assert k["throughput_rps"] is not None
        assert "errors_total" in k
        assert k["cost_usd_per_hour"] == 0.48
        assert "tokens_per_second" in k


def test_ui_kpis_reset_clears_window(make_client):
    with make_client(cost_usd_per_hour=0.1) as c:
        assert c.post("/v1/chat/completions", json=MSG).status_code == 200
        assert c.get("/ui/kpis").json()["requests_total"] >= 1
        reset = c.post("/ui/kpis/reset").json()
        assert reset["requests_total"] == 0
        assert reset["errors_total"] == 0
        assert reset["latency_p50_s"] is None
        assert reset["cost_usd_per_hour"] == 0.1


def test_readiness_reflects_backend(client, backend):
    assert client.get("/readyz").status_code == 200
    backend.healthy = False
    assert client.get("/readyz").status_code == 503


def test_chat_completion_uses_default_model(client, backend):
    r = client.post("/v1/chat/completions", json=MSG)
    assert r.status_code == 200
    body = r.json()
    assert body["model"] == "llama3.2"
    assert body["choices"][0]["message"]["content"] == "hola"
    assert body["usage"]["total_tokens"] == 4
    assert "x-request-id" in r.headers


def test_max_tokens_is_capped(make_client, backend):
    with make_client(max_tokens_limit=100) as c:
        c.post("/v1/chat/completions", json={**MSG, "max_tokens": 10_000})
    assert backend.last_query.params.max_tokens == 100


def test_model_not_allowed(client):
    r = client.post("/v1/chat/completions", json={**MSG, "model": "gpt-4"})
    assert r.status_code == 404
    assert r.json()["error"]["type"] == "invalid_request_error"


def test_validation_error(client):
    assert client.post("/v1/chat/completions", json={"messages": []}).status_code == 422


def test_backend_unavailable_returns_503(client, backend):
    backend.fail = True
    assert client.post("/v1/chat/completions", json=MSG).status_code == 503


def test_streaming_sse(client):
    with client.stream("POST", "/v1/chat/completions", json={**MSG, "stream": True}) as r:
        assert r.status_code == 200
        lines = [ln for ln in r.iter_lines() if ln.startswith("data:")]
    assert lines[-1] == "data: [DONE]"
    chunks = [json.loads(ln[5:]) for ln in lines[:-1]]
    text = "".join(c["choices"][0]["delta"].get("content", "") for c in chunks)
    assert text == "hola"
    assert chunks[-1]["choices"][0]["finish_reason"] == "stop"
    assert chunks[-1]["usage"]["completion_tokens"] == 2


def test_list_models_only_allowed_and_available(client):
    ids = [m["id"] for m in client.get("/v1/models").json()["data"]]
    assert ids == ["llama3.2", "phi3"]


def test_api_key_required_when_configured(make_client):
    with make_client(api_keys=["secret"]) as c:
        assert c.post("/v1/chat/completions", json=MSG).status_code == 401
        ok = c.post("/v1/chat/completions", json=MSG, headers={"Authorization": "Bearer secret"})
        assert ok.status_code == 200
        assert c.get("/healthz").status_code == 200  # probes sin auth


def test_overload_returns_429(client):
    # Simula saturación: limiter con 0 slots libres.
    service = client.app.state.llm_service
    service._limiter = ConcurrencyLimiter(max_concurrency=1, queue_timeout_s=0.01)
    service._limiter._sem._value = 0
    r = client.post("/v1/chat/completions", json=MSG)
    assert r.status_code == 429
    assert r.headers["retry-after"] == "2"


def test_metrics_exposed(client):
    client.post("/v1/chat/completions", json=MSG)
    text = client.get("/metrics/").text
    assert "llm_requests_total" in text
    assert "llm_inflight_requests" in text


def test_model_alias_resolves_to_real_tag(client, backend):
    r = client.post("/v1/chat/completions", json={**MSG, "model": "llama3"})
    assert r.status_code == 200
    assert backend.last_query.model == "llama3.2"


def test_generation_tokens_per_second_metric(client):
    client.post("/v1/chat/completions", json=MSG)
    text = client.get("/metrics/").text
    assert 'llm_generation_tokens_per_second_count{model="llama3.2"}' in text
