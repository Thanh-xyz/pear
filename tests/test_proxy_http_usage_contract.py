"""HTTP-boundary usage regression: injected pipeline only, no sockets or models."""
import asyncio
from copy import deepcopy
import json
import socket
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import create_app

CHAT = "/v1/chat/completions"
SECRET = "INTERNAL_TRACE_NOT_PUBLIC_AP160"
INVALID = [True, False, -1, -100, 0.0, 3.0, -0.5, "3", "", "unknown",
           float("nan"), float("inf"), float("-inf"), [], {}]


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("Only in-process ASGI transport is permitted")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", blocked)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", blocked)


def reject_constant(value):
    raise AssertionError(f"Non-standard JSON constant: {value}")


def assert_http_usage(tokens_in, tokens_out, expected, mode="full", omit=False):
    result = {"tier": "flash", "answer": "Try adding.", "mode": mode,
              "trace": [{"step": "solve", "text": SECRET}] if mode == "hint" else []}
    if not omit:
        result.update(tokens_in=tokens_in, tokens_out=tokens_out)
    pipeline = SimpleNamespace(answer=Mock(return_value=result))
    original_keys = set(result)
    original_trace = deepcopy(result["trace"])
    with TestClient(create_app(pipeline=pipeline), raise_server_exceptions=False) as client:
        response = client.post(CHAT, json={
            "mode": mode, "messages": [{"role": "user", "content": "A hint please"}],
        })
    assert response.status_code == 200, response.text
    body = json.loads(response.text, parse_constant=reject_constant)
    assert body["usage"] == dict(zip(
        ("prompt_tokens", "completion_tokens", "total_tokens"), expected,
    ))
    assert all(value is None or type(value) is int for value in body["usage"].values())
    json.dumps(body, allow_nan=False)
    if mode == "hint":
        assert SECRET not in response.text
        assert body["x_router"]["trace"] == [{"step": "solve"}]
    pipeline.answer.assert_called_once_with("A hint please", mode=mode, force_tier=None)
    assert set(result) == original_keys
    assert result["trace"] == original_trace
    if not omit:
        assert result["tokens_in"] is tokens_in
        assert result["tokens_out"] is tokens_out


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("bad", INVALID)
@pytest.mark.parametrize("other", [0, 7, None])
@pytest.mark.parametrize("side", ["input", "output"])
def test_invalid_count_is_null_not_coerced_or_added(mode, bad, other, side):
    if side == "input":
        assert_http_usage(bad, other, (None, other, None), mode)
    else:
        assert_http_usage(other, bad, (other, None, None), mode)


@pytest.mark.parametrize("bad", INVALID)
def test_both_invalid_counts_do_not_concatenate_or_add(bad):
    assert_http_usage(bad, bad, (None, None, None))


@pytest.mark.parametrize("tokens_in,tokens_out,total", [
    (None, None, None), (None, 0, None), (0, None, None),
    (0, 0, 0), (0, 8, 8), (9, 0, 9), (15, 6, 21),
    (2**63, 4, 2**63 + 4),
])
def test_valid_and_unknown_counts_preserved(tokens_in, tokens_out, total):
    assert_http_usage(tokens_in, tokens_out, (tokens_in, tokens_out, total))


def test_absent_counts_are_unknown():
    assert_http_usage(None, None, (None, None, None), omit=True)


@pytest.mark.parametrize("tokens_in,tokens_out,expected", [
    (0, 0, (0, 0, 0)), (15, 6, (15, 6, 21)),
    (None, 7, (None, 7, None)), (True, "4", (None, None, None)),
])
def test_optional_openai_sdk_over_asgi(tokens_in, tokens_out, expected):
    openai = pytest.importorskip("openai", reason="SDK absent; no dependency installation")
    pipeline = SimpleNamespace(answer=Mock(return_value={
        "tier": "flash", "answer": "A hint", "tokens_in": tokens_in,
        "tokens_out": tokens_out,
    }))

    async def run():
        transport = httpx.ASGITransport(app=create_app(pipeline=pipeline))
        async with httpx.AsyncClient(transport=transport, base_url="http://asgi.invalid") as http:
            async with openai.AsyncOpenAI(
                api_key="offline-placeholder", base_url="http://asgi.invalid/v1",
                http_client=http, max_retries=0,
            ) as sdk:
                response = await sdk.chat.completions.create(
                    model="auto", messages=[{"role": "user", "content": "A hint"}],
                )
                usage = response.usage
                assert usage is not None
                assert (usage.prompt_tokens, usage.completion_tokens, usage.total_tokens) == expected

    asyncio.run(run())
    pipeline.answer.assert_called_once_with("A hint", mode="full", force_tier=None)
