"""Constructor-only validation and mocked client paths; never a live demo."""
import socket
import traceback
from unittest.mock import Mock

import httpx
import pytest

from demo import ProxyDemoClient


TIMEOUT_ERROR = "Invalid client configuration: timeout_s must be a finite positive number"
TRANSPORT_ERROR = "Invalid client configuration: transport must be callable or None"
MARKER = "PRIVATE_CONFIG_AP502"
COMPLETION = {"choices": [{"message": {"role": "assistant", "content": "answer"}}]}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    spies = []
    for module, name in [(httpx, "request"), (socket, "socket"),
                         (socket, "create_connection"), (socket, "getaddrinfo")]:
        spy = Mock(side_effect=AssertionError("HTTP/network forbidden"))
        monkeypatch.setattr(module, name, spy)
        spies.append(spy)
    yield
    for spy in spies:
        spy.assert_not_called()


@pytest.mark.parametrize("timeout", [True, False, None, "1", MARKER, "NaN", [], {},
                                    complex(1, 0), float("nan"), float("inf"),
                                    -float("inf"), 0, 0.0, -0.0, -1, -0.25,
                                    10 ** 400, -(10 ** 400)],
                         ids=lambda value: type(value).__name__)
@pytest.mark.parametrize("default_transport", [False, True])
def test_invalid_timeout_fails_before_any_request(timeout, default_transport, monkeypatch):
    transport = Mock(side_effect=AssertionError("transport forbidden"))
    http = Mock(side_effect=AssertionError("HTTP forbidden"))
    monkeypatch.setattr(ProxyDemoClient, "_http", http)
    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(timeout_s=timeout, transport=None if default_transport else transport)
    assert str(caught.value) == TIMEOUT_ERROR
    displayed = "".join(traceback.format_exception(caught.type, caught.value, caught.tb))
    assert MARKER not in displayed
    assert "OverflowError" not in displayed
    assert caught.value.__cause__ is None
    transport.assert_not_called()
    http.assert_not_called()


class NoInspection:
    def __bool__(self):
        raise AssertionError("must not inspect truthiness")

    def __repr__(self):
        raise AssertionError("must not expose configuration")


@pytest.mark.parametrize("transport", [False, True, 0, 1, "", MARKER, [], {}, NoInspection()])
def test_noncallable_transport_is_configuration_error(transport, monkeypatch):
    http = Mock(side_effect=AssertionError("HTTP forbidden"))
    monkeypatch.setattr(ProxyDemoClient, "_http", http)
    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(transport=transport)
    assert str(caught.value) == TRANSPORT_ERROR
    assert MARKER not in str(caught.value)
    http.assert_not_called()


@pytest.mark.parametrize("timeout", [1, 7.25, 5e-324, 1e308])
def test_valid_timeout_preserves_custom_transport(timeout):
    transport = Mock(side_effect=[{"status": "ok"}, COMPLETION])
    client = ProxyDemoClient(timeout_s=timeout, transport=transport)
    transport.assert_not_called()
    assert client.timeout_s == timeout
    assert client.get_health() == {"status": "ok"}
    assert client.ask("question")["answer"] == "answer"
    assert transport.call_args_list[0].args == ("GET", "/health", None)
    assert transport.call_args_list[1].args == (
        "POST", "/v1/chat/completions",
        {"model": "auto", "mode": "full", "messages": [{"role": "user", "content": "question"}]})


@pytest.mark.parametrize("truthiness", [False, None])
def test_callable_is_kept_without_boolean_evaluation(truthiness):
    class Transport:
        def __bool__(self):
            if truthiness is None:
                raise AssertionError("must not call __bool__")
            return False

        def __call__(self, method, path, payload):
            return {"status": "ok"} if path == "/health" else COMPLETION

    transport = Transport()
    client = ProxyDemoClient(transport=transport)
    assert client._transport is transport
    assert client.get_health() == {"status": "ok"}
    assert client.ask("question")["answer"] == "answer"


def test_none_transport_keeps_mocked_http_and_default_base_url(monkeypatch):
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return httpx.Response(200, json={"status": "ok"} if method == "GET" else COMPLETION,
                              request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    client = ProxyDemoClient(transport=None)
    assert calls == []
    assert client.get_health() == {"status": "ok"}
    assert client.ask("question")["answer"] == "answer"
    assert calls == [
        ("GET", "http://127.0.0.1:8000/health", {"json": None, "timeout": 120.0}),
        ("POST", "http://127.0.0.1:8000/v1/chat/completions", {
            "json": {"model": "auto", "mode": "full", "messages": [{"role": "user", "content": "question"}]},
            "timeout": 120.0}),
    ]
