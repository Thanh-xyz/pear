"""AP550: configuration syntax only, with all network paths forbidden."""
import socket
import traceback
from unittest.mock import Mock

import httpx
import pytest

from demo import ProxyDemoClient


ERROR = "Invalid client configuration: base_url must be an absolute HTTP(S) URL with hostname, without credentials, query or fragment"
MARKER = "PRIVATE_AP550"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    spies = []
    for module, name in [(httpx, "request"), (socket, "socket"),
                         (socket, "create_connection"), (socket, "getaddrinfo")]:
        spy = Mock(side_effect=AssertionError("network forbidden"))
        monkeypatch.setattr(module, name, spy)
        spies.append(spy)
    yield
    for spy in spies:
        spy.assert_not_called()


class NoInspection:
    def __repr__(self):
        raise AssertionError("must not expose input")

    def __bool__(self):
        raise AssertionError("must not inspect input truthiness")


@pytest.mark.parametrize("url", [
    None, False, True, 1, b"http://localhost", [], {}, NoInspection(), "",
    " ", "/proxy", "localhost:8000", "//localhost", "ftp://localhost",
    "http://", "http:///path", "http://:8000", "http://user@localhost",
    f"http://user:{MARKER}@localhost", "http://@localhost",
    "http://localhost?", f"http://localhost?key={MARKER}",
    "http://localhost#", f"http://localhost#{MARKER}",
    "http://localhost:", "http://localhost:abc", "http://localhost:-1",
    "http://localhost:65536", "http://localhost:1:2", "http://[::1",
    "http://[not-ipv6]", "http://bad\\host", "http://bad%20host",
    "http://-bad", "http://bad..host", "http://localhost/with space",
    " http://localhost", "http://localhost\n", "http://local\thost",
    "http://localhost/\x00", "http://localhost/\x7f", "http://localhost/\x85",
    "http://localhost/\u2003", "http://localhost：8000",
], ids=lambda value: type(value).__name__)
@pytest.mark.parametrize("custom", [False, True])
def test_invalid_base_url_is_sanitized_before_transport(url, custom, monkeypatch):
    transport = Mock(side_effect=AssertionError("transport forbidden"))
    http = Mock(side_effect=AssertionError("HTTP forbidden"))
    monkeypatch.setattr(ProxyDemoClient, "_http", http)
    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(url, transport=transport if custom else None)
    assert str(caught.value) == ERROR
    displayed = "".join(traceback.format_exception(caught.type, caught.value, caught.tb))
    assert MARKER not in displayed
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__ or caught.value.__context__ is None
    transport.assert_not_called()
    http.assert_not_called()


@pytest.mark.parametrize("base", [
    "http://localhost", "http://localhost:8000", "http://127.0.0.1:80",
    "http://[::1]:8000", "https://[2001:db8::1]", "https://example.org/proxy",
    "HTTPS://example.org/prefix/nested", "https://example.org/caf%C3%A9",
    "http://localhost:0", "http://localhost:65535",
])
@pytest.mark.parametrize("suffix", ["", "/", "///"])
def test_valid_base_and_paths_use_mocked_http(base, suffix, monkeypatch):
    calls = []

    def request(method, url, **kwargs):
        calls.append((method, url))
        data = ({"choices": [{"message": {"content": "answer"}}]}
                if method == "POST" else {"status": "ok"})
        return httpx.Response(200, json=data, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    client = ProxyDemoClient(base + suffix)
    assert calls == []
    assert client.base_url == base
    client.get_stats()
    assert client.ask("question")["answer"] == "answer"
    assert calls == [("GET", base + "/stats"), ("POST", base + "/v1/chat/completions")]


def test_falsey_callable_transport_preserved():
    class Transport:
        def __bool__(self):
            raise AssertionError("truthiness forbidden")

        def __call__(self, method, path, payload):
            return {"path": path}

    transport = Transport()
    client = ProxyDemoClient("http://localhost/proxy///", transport=transport)
    assert client._transport is transport
    assert client.get_stats() == {"path": "/stats"}
    assert client.base_url == "http://localhost/proxy"
