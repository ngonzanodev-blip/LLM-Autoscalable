"""Inference Router: model=auto → small | large según contexto."""

MSG = {"messages": [{"role": "user", "content": "hola"}]}


def test_auto_routes_to_small_by_default(make_client, backend):
    with make_client(
        router_enabled=True,
        router_small_model="llama3.2",
        router_large_model="phi3",
    ) as c:
        r = c.post("/v1/chat/completions", json={**MSG, "model": "auto"})
    assert r.status_code == 200
    assert r.json()["model"] == "llama3.2"
    assert backend.last_query.model == "llama3.2"


def test_auto_routes_to_large_on_long_prompt(make_client, backend):
    long_msg = {
        "model": "auto",
        "messages": [{"role": "user", "content": "x" * 900}],
    }
    with make_client(
        router_enabled=True,
        router_small_model="llama3.2",
        router_large_model="phi3",
        router_char_threshold=800,
    ) as c:
        r = c.post("/v1/chat/completions", json=long_msg)
    assert r.status_code == 200
    assert r.json()["model"] == "phi3"


def test_auto_routes_to_large_on_max_tokens(make_client, backend):
    with make_client(
        router_enabled=True,
        router_small_model="llama3.2",
        router_large_model="phi3",
        router_max_tokens_threshold=256,
    ) as c:
        r = c.post(
            "/v1/chat/completions",
            json={**MSG, "model": "auto", "max_tokens": 512},
        )
    assert r.status_code == 200
    assert r.json()["model"] == "phi3"


def test_explicit_model_bypasses_router(make_client, backend):
    with make_client(
        router_enabled=True,
        router_small_model="llama3.2",
        router_large_model="phi3",
    ) as c:
        r = c.post("/v1/chat/completions", json={**MSG, "model": "phi3"})
    assert r.status_code == 200
    assert r.json()["model"] == "phi3"