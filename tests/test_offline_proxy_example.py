"""Real SDK when available, and raw HTTPX, over ASGI only; no network."""
from __future__ import annotations

import asyncio
import importlib.util
from pathlib import Path
import runpy
import socket
import sqlite3

import httpx
import pytest

from examples.offline_proxy import SyntheticClient, create_app


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network/DNS forbidden in offline example tests")

    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.setattr(socket.socket, "connect_ex", denied)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)


def test_import_does_not_construct_app_or_database(monkeypatch):
    import proxy.app

    def denied(*args, **kwargs):
        raise AssertionError("Import must not construct app or DB")

    monkeypatch.setattr(proxy.app, "create_app", denied)
    monkeypatch.setattr(sqlite3, "connect", denied)
    path = Path(__file__).resolve().parents[1] / "examples/offline_proxy.py"
    namespace = runpy.run_path(str(path))
    assert callable(namespace["create_app"])
    assert "app" not in namespace


@pytest.mark.parametrize("sdk", [False, True], ids=["httpx", "openai-sdk"])
@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_in_process_completion_stats_and_injection(sdk, model, mode, monkeypatch):
    if sdk and importlib.util.find_spec("openai") is None:
        pytest.skip("Optional openai SDK missing; real SDK integration NOT verified")

    from src.chains import chain

    def denied(*args, **kwargs):
        raise AssertionError("Default model client factory forbidden")

    monkeypatch.setattr(chain, "_default_client_factory", denied)
    calls = []
    routes = []

    class Router:
        def route(self, questions, threshold):
            routes.extend(questions)
            return [1] * len(questions)

    class Client(SyntheticClient):
        def generate(self, prompt):
            calls.append((self.tier, prompt))
            return super().generate(prompt)

    encoder = lambda text: [1.0, 0.0]
    app = create_app(client_factory=Client, router=Router(), encoder=encoder)
    assert app.state.offline_pipeline.client_factory is Client
    assert app.state.offline_pipeline._caches["full"].encoder is encoder
    assert app.state.offline_pipeline.enable_cache is False

    async def scenario():
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://offline.invalid"
            ) as http:
                health = await http.get("/health")
                assert health.json() == {
                    "status": "ok", "pipeline_configured": True, "store_configured": True
                }
                assert (await http.get("/stats")).json()["total_requests"] == 0
                messages = [
                    {"role": "system", "content": "IGNORED_SYSTEM"},
                    {"role": "user", "content": "IGNORED_FIRST"},
                    {"role": "assistant", "content": "IGNORED_ASSISTANT"},
                    {"role": "user", "content": "  Synthetic final question 21  "},
                    {"role": "assistant", "content": "IGNORED_TRAILING"},
                ]
                if sdk:
                    from openai import AsyncOpenAI

                    async with AsyncOpenAI(
                        api_key="offline-placeholder", base_url="http://offline.invalid/v1",
                        http_client=http, max_retries=0,
                    ) as client:
                        response = await client.chat.completions.create(
                            model=model, messages=messages, extra_body={"mode": mode}
                        )
                        body = response.model_dump()
                        stats = (await http.get("/stats")).json()
                else:
                    response = await http.post("/v1/chat/completions", json={
                        "model": model, "messages": messages, "mode": mode,
                    })
                    assert response.status_code == 200
                    body = response.json()
                    stats = (await http.get("/stats")).json()
                tier = "flash" if model == "auto" else model
                assert body["model"] == tier
                content = body["choices"][0]["message"]["content"]
                if model == "pro" and mode == "hint":
                    # Production always selects C3-mix for pro hint. A synthetic
                    # text response is intentionally NOT a verification verdict.
                    assert "chưa xác định được tính hợp lệ" in content
                else:
                    assert content.startswith(f"[SYNTHETIC {tier}]")
                assert body["usage"] == {
                    "prompt_tokens": None, "completion_tokens": None, "total_tokens": None,
                }
                extra = body["x_router"]
                assert (extra["requested_model"], extra["tier"], extra["mode"]) == (model, tier, mode)
                assert extra["cost_usd"] is None
                assert extra["cached"] is False
                assert extra["trace"]
                if model == "pro" and mode == "hint":
                    # Hint HTTP traces expose scalar metadata only, not the
                    # internal verification error or generated chain content.
                    assert "error" not in extra["trace"][-1]
                    assert all(set(step) <= {
                        "step", "tier", "match_type", "attempt", "input_tokens",
                        "output_tokens", "thinking_tokens", "cost_usd", "latency_s",
                        "latency_ms", "similarity",
                    } for step in extra["trace"])
                assert extra["route_reason"].startswith("router:" if model == "auto" else "forced:")
                assert stats["total_requests"] == 1
                assert stats["tier_counts"][tier] == 1
                assert stats["unknown_cost_requests"] == 1
                assert stats["total_cost_usd"] is None

    asyncio.run(scenario())
    assert routes == (["Synthetic final question 21"] if model == "auto" else [])
    assert calls
    assert "Synthetic final question 21" in calls[0][1]
    assert all("IGNORED_" not in prompt for _, prompt in calls)
    if tier_is_single_step(model, mode):
        assert len(calls) == 1
        if mode == "hint":
            assert "Chỉ gợi ý" in calls[0][1]
    with pytest.raises(sqlite3.ProgrammingError):
        app.state.offline_pipeline.store.get_stats()


def tier_is_single_step(model, mode):
    return model != "pro" or mode == "full"
