"""Offline SDK -> ASGI -> finite spy regression for the last-user contract."""
import asyncio
import os
import socket

import httpx
import pytest
from openai import AsyncOpenAI, BadRequestError

from examples.proxy_multiturn_sdk_offline import (
    PipelineSpy, compare_transports, conversation,
)
from proxy.app import create_app


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    # No real environment values (including credentials) are consulted.
    monkeypatch.setattr(os, "environ", {})

    def blocked(*args, **kwargs):
        raise AssertionError("Socket/network access forbidden")

    # Leave socketpair available for asyncio's local wakeup mechanism only.
    for name in ("connect", "connect_ex", "bind", "listen", "sendto"):
        monkeypatch.setattr(socket.socket, name, blocked)
    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
def test_multiturn_sdk_http_parity_and_history_loss(model, mode):
    first = asyncio.run(compare_transports(conversation(), model=model, mode=mode))
    second = asyncio.run(compare_transports(
        conversation("entirely different history", "\tSolve x + 2 = 5  "),
        model=model, mode=mode,
    ))
    expected_call = {"question": "Solve x + 2 = 5", "mode": mode,
                     "force_tier": None if model == "auto" else model}
    assert first["calls"] == second["calls"] == [expected_call, expected_call]
    assert first["completion"] == second["completion"]
    body = first["completion"]
    tier = "flash" if model == "auto" else model
    assert body["choices"][0]["message"]["content"] == f"[SYNTHETIC {tier}:{mode}] Solve x + 2 = 5"
    assert body["model"] == tier
    assert body["usage"] == {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}
    assert body["x_router"] == {
        "requested_model": model, "tier": tier,
        "route_reason": "synthetic_auto" if model == "auto" else "forced",
        "cached": False, "cost_usd": None, "latency_ms": None,
        "router_ms": None, "mode": mode,
        "trace": [{"step": "synthetic", "tier": tier}],
    }


@pytest.mark.parametrize("messages", [
    [{"role": "system", "content": "not a question"},
     {"role": "assistant", "content": "also not a user"}],
    conversation(final=" \t\n"),  # Auxiliary AP062 control, not the main matrix.
])
def test_invalid_user_sdk_http_reject_before_pipeline(messages):
    async def run():
        spy = PipelineSpy(max_calls=0)
        app = create_app(pipeline=spy)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://offline.invalid", trust_env=False,
        ) as http:
            async with AsyncOpenAI(
                api_key="offline-placeholder", organization="offline", project="offline",
                base_url="http://offline.invalid/v1", http_client=http, max_retries=0,
            ) as sdk:
                with pytest.raises(BadRequestError) as error:
                    await sdk.chat.completions.create(model="auto", messages=messages)
                response = await http.post("/v1/chat/completions", json={
                    "model": "auto", "messages": messages,
                })
                assert error.value.status_code == response.status_code == 400
                assert error.value.response.json() == response.json() == {
                    "detail": "A non-empty user message is required.",
                }
        assert spy.calls == []

    asyncio.run(run())
