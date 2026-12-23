"""Exercise the real demo HTTP boundary with request doubles, never sockets."""
import json
import socket
import traceback

import httpx
import pytest

from demo import ProxyDemoClient


MARKER = "SYNTHETIC_PRIVATE_BODY_AP437"
DECODE_ERROR = "Phản hồi từ proxy không phải JSON hợp lệ."
HTTP_ERROR = "Không thể hoàn tất yêu cầu tới proxy."


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network forbidden")
    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)
    monkeypatch.setattr(httpx, "request", forbidden)


def invoke(client, operation):
    return getattr(client, operation)("question") if operation == "ask" else getattr(client, operation)()


def assert_public_error(exc, message):
    assert type(exc) is RuntimeError
    assert str(exc) == message
    assert exc.__cause__ is None
    assert exc.__suppress_context__ is True
    displayed = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    assert MARKER not in str(exc)
    assert MARKER not in displayed
    assert "JSONDecodeError" not in displayed


@pytest.mark.parametrize("operation", ["ask", "get_health", "get_stats"])
@pytest.mark.parametrize("body", [f"<html>{MARKER}</html>", "", '{"secret":"' + MARKER])
def test_success_status_invalid_json_is_public_error(monkeypatch, operation, body):
    def request(method, url, **kwargs):
        return httpx.Response(200, content=body.encode(), request=httpx.Request(method, url))
    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(RuntimeError) as caught:
        invoke(ProxyDemoClient(), operation)
    assert_public_error(caught.value, DECODE_ERROR)


def test_decoder_message_and_document_are_suppressed(monkeypatch):
    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            raise json.JSONDecodeError(MARKER, MARKER, 0)

    monkeypatch.setattr(httpx, "request", lambda *a, **kw: Response())
    with pytest.raises(RuntimeError) as caught:
        ProxyDemoClient().get_health()
    assert MARKER in str(caught.value.__context__)
    assert_public_error(caught.value, DECODE_ERROR)


@pytest.mark.parametrize("error_type", [httpx.ConnectError, httpx.ReadTimeout, httpx.HTTPStatusError])
def test_http_errors_keep_existing_normalization(monkeypatch, error_type):
    def request(method, url, **kwargs):
        req = httpx.Request(method, url)
        if error_type is httpx.HTTPStatusError:
            # A failing status must be handled before attempting JSON decoding.
            return httpx.Response(503, content=MARKER.encode(), request=req)
        raise error_type(MARKER, request=req)
    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(RuntimeError) as caught:
        ProxyDemoClient().get_stats()
    assert_public_error(caught.value, HTTP_ERROR)


@pytest.mark.parametrize("payload,message", [
    ([], "Invalid proxy response: expected mapping"),
    ({}, "Missing answer in proxy response"),
    ({"choices": [{"message": {"content": "answer"}}], "usage": []},
     "Invalid proxy response: usage must be a mapping or null"),
])
def test_valid_json_still_reaches_ask_validator(monkeypatch, payload, message):
    monkeypatch.setattr(httpx, "request", lambda method, url, **kw: httpx.Response(
        200, json=payload, request=httpx.Request(method, url)))
    with pytest.raises(ValueError) as caught:
        ProxyDemoClient().ask("question")
    assert str(caught.value) == message


def test_valid_gets_and_post_preserve_payload_url_and_timeout(monkeypatch):
    calls = []
    completion = {"choices": [{"message": {"content": "public answer"}}],
                  "usage": {"total_tokens": 7}, "x_router": {"tier": "local"}}
    responses = [{"status": "ok"}, {"total_requests": 3}, completion]

    def request(method, url, **kwargs):
        calls.append((method, url, kwargs))
        return httpx.Response(200, json=responses[len(calls) - 1], request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    client = ProxyDemoClient(base_url="http://proxy.invalid/root/", timeout_s=7.25)
    assert client.get_health() == responses[0]
    assert client.get_stats() == responses[1]
    result = client.ask("question", mode="hint", model="local")
    assert result["answer"] == "public answer"
    assert result["usage"]["total_tokens"] == 7
    assert result["tier"] == "local"
    assert calls == [
        ("GET", "http://proxy.invalid/root/health", {"json": None, "timeout": 7.25}),
        ("GET", "http://proxy.invalid/root/stats", {"json": None, "timeout": 7.25}),
        ("POST", "http://proxy.invalid/root/v1/chat/completions", {
            "json": {"model": "local", "mode": "hint", "messages": [{"role": "user", "content": "question"}]},
            "timeout": 7.25}),
    ]


@pytest.mark.parametrize("error_type", [TypeError, AttributeError, RuntimeError])
@pytest.mark.parametrize("stage", ["request", "decode"])
def test_programming_errors_are_not_normalized(monkeypatch, error_type, stage):
    error = error_type("programming fault")

    class Response:
        def raise_for_status(self):
            pass

        def json(self):
            raise error

    def request(*args, **kwargs):
        if stage == "request":
            raise error
        return Response()

    monkeypatch.setattr(httpx, "request", request)
    with pytest.raises(error_type) as caught:
        ProxyDemoClient().get_health()
    assert caught.value is error


def test_custom_transport_value_error_is_unchanged():
    error = ValueError("custom transport error")

    def transport(*args):
        raise error

    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(transport=transport).ask("question")
    assert caught.value is error
