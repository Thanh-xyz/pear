"""Unknown top-level request fields fail closed, over HTTP and SDK, offline."""
import asyncio
import socket
import sys
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from proxy.app import ChatCompletionRequest, create_app
from proxy.pipeline import ProxyPipeline
from proxy.store import RequestStore
from src.cache import SemanticCache

CHAT = "/v1/chat/completions"
MESSAGES = [{"role": "user", "content": "Synthetic question 21"}]
OPTIONS = [
    {"n": 1}, {"n": None}, {"top_p": 1}, {"top_p": None},
    {"tools": []}, {"tools": None},
    {"response_format": {"type": "json_object"}}, {"response_format": None},
    {"temprature": 0.2}, {"max_token": 50}, {"unexpected": None},
    {"n": 1, "top_p": 0.5, "tools": [], "response_format": None},
]


@pytest.fixture(autouse=True)
def deny_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError("Network forbidden in unknown option tests")

    for name in ("connect", "connect_ex", "bind", "listen", "sendto"):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ("getaddrinfo", "create_connection"):
        monkeypatch.setattr(socket, name, denied)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", denied)
    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", denied)


def assert_unknown(body, options):
    errors = body["detail"]
    assert {tuple(e["loc"]) for e in errors} == {("body", key) for key in options}
    assert all(e["type"] == "extra_forbidden" for e in errors)


@pytest.fixture
def seeded():
    router = SimpleNamespace(route=Mock(side_effect=AssertionError("Router forbidden")))
    factory = Mock(side_effect=AssertionError("Client creation forbidden"))
    encoder = Mock(return_value=[1.0, 0.0])
    with RequestStore(":memory:") as store:
        pipeline = ProxyPipeline(
            router=router, store=store, client_factory=factory,
            cache=SemanticCache(encoder=encoder),
        )
        for mode in ("full", "hint"):
            pipeline._caches[mode].put("Synthetic question 21", "Seeded answer", "flash")
        encoder.reset_mock()
        for cache in pipeline._caches.values():
            cache.get = Mock(wraps=cache.get)
            cache.put = Mock(wraps=cache.put)
        pipeline.answer = Mock(wraps=pipeline.answer)
        store.log_request = Mock(wraps=store.log_request)
        yield create_app(pipeline=pipeline), pipeline, store, router, factory, encoder


def assert_untouched(state):
    _, pipeline, store, router, factory, encoder = state
    pipeline.answer.assert_not_called()
    store.log_request.assert_not_called()
    router.route.assert_not_called()
    factory.assert_not_called()
    encoder.assert_not_called()
    for cache in pipeline._caches.values():
        cache.get.assert_not_called()
        cache.put.assert_not_called()


@pytest.mark.parametrize("options", OPTIONS)
@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_unknown_http_rejected_without_side_effects(seeded, options, model, mode):
    with TestClient(seeded[0]) as client:
        before = client.get("/stats").json()
        health = client.get("/health").json()
        response = client.post(CHAT, json={
            "messages": MESSAGES, "model": model, "mode": mode,
            "stream": False, "temperature": None, "max_tokens": None, **options,
        })
        assert response.status_code == 422
        assert_unknown(response.json(), options)
        assert client.get("/stats").json() == before
        assert client.get("/health").json() == health
        assert_untouched(seeded)
        accepted = client.post(CHAT, json={"messages": MESSAGES, "mode": mode})
        assert accepted.status_code == 200
        assert accepted.json()["choices"][0]["message"]["content"] == "Seeded answer"
        assert accepted.json()["x_router"]["cached"] is True


@pytest.mark.parametrize("options", OPTIONS)
def test_unknown_precedes_lazy_construction(monkeypatch, options):
    pipeline = Mock(side_effect=AssertionError("Lazy pipeline forbidden"))
    store = Mock(side_effect=AssertionError("Lazy store forbidden"))
    monkeypatch.setitem(sys.modules, "proxy.pipeline", SimpleNamespace(ProxyPipeline=pipeline))
    monkeypatch.setitem(sys.modules, "proxy.store", SimpleNamespace(RequestStore=store))
    app = create_app()
    with TestClient(app) as client:
        before = client.get("/health").json()
        assert before == {"status": "ok", "pipeline_configured": False, "store_configured": False}
        response = client.post(CHAT, json={"messages": MESSAGES, **options})
        assert response.status_code == 422
        assert_unknown(response.json(), options)
        assert client.get("/health").json() == before
    pipeline.assert_not_called()
    store.assert_not_called()


def test_sdk_unknown_options_and_valid_recovery(seeded):
    openai = pytest.importorskip("openai", reason="SDK absent; SDK check not verified")

    async def scenario():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=seeded[0]), trust_env=False,
        ) as http:
            async with openai.AsyncOpenAI(
                api_key="offline-placeholder", organization="offline", project="offline",
                base_url="http://offline.invalid/v1", http_client=http, max_retries=0,
            ) as sdk:
                for options in OPTIONS:
                    # extra_body also exercises misspelled names and explicit nulls
                    # which have no named SDK argument.
                    with pytest.raises(openai.UnprocessableEntityError) as caught:
                        await sdk.chat.completions.create(
                            model="auto", messages=MESSAGES, extra_body=options,
                        )
                    assert caught.value.status_code == 422
                    assert_unknown(caught.value.response.json(), options)
                # Named SDK fields take the same rejection path.
                for options in ({"n": 1}, {"top_p": 1}, {"tools": []},
                                {"response_format": {"type": "json_object"}}):
                    with pytest.raises(openai.UnprocessableEntityError) as caught:
                        await sdk.chat.completions.create(model="auto", messages=MESSAGES, **options)
                    assert_unknown(caught.value.response.json(), options)
                assert_untouched(seeded)
                assert seeded[2].get_stats()["total_requests"] == 0
                for mode in ("full", "hint"):
                    accepted = await sdk.chat.completions.create(
                        model="auto", messages=MESSAGES, stream=False,
                        temperature=None, max_tokens=None, extra_body={"mode": mode},
                    )
                    assert accepted.choices[0].message.content == "Seeded answer"
                    assert accepted.x_router["cached"] is True
                assert seeded[2].get_stats()["total_requests"] == 2
                seeded[3].route.assert_not_called()
                seeded[4].assert_not_called()

    asyncio.run(scenario())


def test_openapi_top_level_allowlist():
    schema = create_app().openapi()["components"]["schemas"]["ChatCompletionRequest"]
    assert schema["additionalProperties"] is False
    assert set(schema["properties"]) == set(ChatCompletionRequest.model_fields) == {
        "model", "messages", "mode", "temperature", "max_tokens", "stream",
    }
