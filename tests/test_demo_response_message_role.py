"""Offline checks of the displayed first message's declared role."""
from collections import UserDict
from copy import deepcopy
import socket

import pytest

from demo import ProxyDemoClient


ERROR = "Invalid proxy response: message role must be assistant"
PRIVATE = "PRIVATE_RESPONSE_CONTENT"
MISSING = object()
BAD_ROLES = ["user", "system", "tool", None, True, False, [], {},
             [PRIVATE], {"private": PRIVATE}, "", "Assistant", " assistant ", 1]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("HTTP/network forbidden")
    monkeypatch.setattr(ProxyDemoClient, "_http", forbidden)
    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)


def completion(role=MISSING):
    message = UserDict(content=PRIVATE)
    if role is not MISSING:
        message["role"] = role
    return {"choices": [{"message": message}]}


@pytest.mark.parametrize("role", BAD_ROLES)
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_ask_rejects_declared_non_assistant_without_disclosing_response(role, mode):
    response = completion(role)
    original = deepcopy(response)

    def transport(method, path, payload):
        assert (method, path) == ("POST", "/v1/chat/completions")
        assert payload["mode"] == mode
        return response

    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(transport=transport).ask("synthetic question", mode=mode)
    assert str(caught.value) == ERROR
    assert PRIVATE not in str(caught.value)
    assert caught.value.__cause__ is None
    assert response == original


@pytest.mark.parametrize("role", ["assistant", MISSING], ids=["assistant", "legacy-missing"])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_assistant_and_legacy_missing_role_are_accepted(role, mode):
    response = completion(role)
    original = deepcopy(response)
    client = ProxyDemoClient(transport=lambda *_: response)
    result = client.ask("synthetic question", mode=mode)
    assert result["answer"] == PRIVATE
    assert result["mode"] == mode
    pair = client.compare_auto_vs_pro("synthetic question", mode=mode)
    assert pair["auto"] == result
    assert pair["pro"] == result
    assert response == original


@pytest.mark.parametrize("role", BAD_ROLES)
@pytest.mark.parametrize("bad_model", ["auto", "pro"])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_compare_rejects_invalid_role_on_either_branch(role, bad_model, mode):
    def transport(method, path, payload):
        assert (method, path) == ("POST", "/v1/chat/completions")
        assert payload["mode"] == mode
        return completion(role if payload["model"] == bad_model else "assistant")

    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(transport=transport).compare_auto_vs_pro("synthetic question", mode=mode)
    assert str(caught.value) == ERROR
    assert PRIVATE not in str(caught.value)


def test_first_choice_role_is_not_rescued_by_a_later_assistant():
    response = completion("user")
    response["choices"].append(completion("assistant")["choices"][0])
    with pytest.raises(ValueError, match=f"^{ERROR}$"):
        ProxyDemoClient(transport=lambda *_: response).ask("synthetic question")
