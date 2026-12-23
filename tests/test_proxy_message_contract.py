"""Nested message allowlist, validated offline before lazy state is touched."""
import asyncio
import os
import socket
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import ChatMessage, create_app

CHAT = "/v1/chat/completions"
EXTRAS = [
    {"tool_calls": [{"id": "synthetic", "type": "function", "function": {
        "name": "example", "arguments": "{}",
    }}]},
    {"tool_calls": None},
    {"function_call": {"name": "example", "arguments": "{}"}},
    {"function_call": None},
    {"custom_field": "synthetic"},
    {"custom_field": None},
    {"name": "synthetic"},
    {"tool_call_id": "synthetic"},
    {"tool_calls": [], "function_call": None, "custom_field": True},
]


def conversation():
    return [
        {"role": "system", "content": "Synthetic context"},
        {"role": "user", "content": "Old question"},
        {"role": "assistant", "content": "Old answer"},
        {"role": "user", "content": "  Last question  "},
        {"role": "assistant", "content": "Trailing context"},
    ]


def payload(index, extra, **options):
    messages = conversation()
    messages[index].update(extra)
    return {"messages": messages, **options}


def assert_rejected(response, index, extra):
    assert response.status_code == 422
    errors = response.json()["detail"]
    assert {tuple(e["loc"]) for e in errors} == {
        ("body", "messages", index, field) for field in extra
    }
    assert all(e["type"] == "extra_forbidden" for e in errors)


@pytest.fixture(autouse=True)
def offline_only(monkeypatch):
    monkeypatch.setattr(os, "environ", {})

    def denied(*args, **kwargs):
        raise AssertionError("Network forbidden in message contract tests")

    for name in ("connect", "connect_ex", "bind", "listen", "sendto"):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ("getaddrinfo", "create_connection"):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", denied)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", denied)


@pytest.mark.parametrize("index", range(5))
@pytest.mark.parametrize("extra", EXTRAS)
@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_nested_extras_never_reach_answer(index, extra, model, mode):
    pipeline = Mock(spec=["answer"])
    with TestClient(create_app(pipeline=pipeline)) as client:
        response = client.post(CHAT, json=payload(index, extra, model=model, mode=mode))
    assert_rejected(response, index, extra)
    pipeline.answer.assert_not_called()


@pytest.mark.parametrize("index", range(5))
@pytest.mark.parametrize("extra", EXTRAS)
def test_nested_extras_precede_pipeline_store_and_client_creation(monkeypatch, index, extra):
    client_factory = Mock(side_effect=AssertionError("Client creation forbidden"))
    pipeline = Mock(side_effect=lambda **kw: client_factory())
    store = Mock(side_effect=AssertionError("Store creation forbidden"))
    monkeypatch.setitem(sys.modules, "proxy.pipeline", SimpleNamespace(ProxyPipeline=pipeline))
    monkeypatch.setitem(sys.modules, "proxy.store", SimpleNamespace(RequestStore=store))
    with TestClient(create_app()) as client:
        before = client.get("/health").json()
        assert before == {"status": "ok", "pipeline_configured": False, "store_configured": False}
        assert_rejected(client.post(CHAT, json=payload(index, extra)), index, extra)
        assert client.get("/health").json() == before
    pipeline.assert_not_called()
    store.assert_not_called()
    client_factory.assert_not_called()


def test_sdk_nested_rejection_and_valid_recovery():
    openai = pytest.importorskip("openai", reason="SDK absent; SDK check not verified")

    async def run():
        pipeline = Mock(spec=["answer"])
        pipeline.answer.return_value = {"tier": "flash", "answer": "Synthetic answer"}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(pipeline=pipeline)), trust_env=False,
        ) as http:
            async with openai.AsyncOpenAI(
                api_key="offline-placeholder", organization="offline", project="offline",
                base_url="http://offline.invalid/v1", http_client=http, max_retries=0,
            ) as sdk:
                for index in range(5):
                    for extra in EXTRAS:
                        with pytest.raises(openai.UnprocessableEntityError) as caught:
                            await sdk.chat.completions.create(model="auto", **payload(index, extra))
                        assert_rejected(caught.value.response, index, extra)
                pipeline.answer.assert_not_called()
                for model in ("auto", "local", "flash", "pro"):
                    for mode in ("full", "hint"):
                        pipeline.reset_mock()
                        result = await sdk.chat.completions.create(
                            model=model, messages=conversation(), extra_body={"mode": mode},
                        )
                        assert result.choices[0].message.content == "Synthetic answer"
                        pipeline.answer.assert_called_once_with(
                            "Last question", mode=mode, force_tier=None if model == "auto" else model,
                        )
    asyncio.run(run())


def test_openapi_message_allowlist():
    schema = create_app().openapi()["components"]["schemas"]["ChatMessage"]
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == set(ChatMessage.model_fields) == {"role", "content"}
