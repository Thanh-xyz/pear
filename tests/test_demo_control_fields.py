"""Strict display controls, synthetic transports only; no server or Gradio."""
from collections import UserDict
from copy import deepcopy
import socket

import pytest

from demo import ProxyDemoClient, format_metrics_markdown, format_tier_badge


SECRET = "PRIVATE_RESPONSE_CANARY_AP454"
INVALID = ["false", "", 0, 1, [], [SECRET], {}, {"private": SECRET}, (), True, False]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network forbidden")
    monkeypatch.setattr(ProxyDemoClient, "_http", forbidden)
    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)


def completion(router=None, **extra):
    return {"choices": [{"message": {"content": SECRET}}],
            "x_router": router, **extra}


def ask(response, mode="full", model="auto"):
    original = deepcopy(response)
    def transport(method, path, payload):
        assert (method, path) == ("POST", "/v1/chat/completions")
        assert payload["mode"] == mode and payload["model"] == model
        return response
    try:
        return ProxyDemoClient(transport=transport).ask("Question", mode=mode, model=model)
    finally:
        assert response == original


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
@pytest.mark.parametrize("field,value,message", [
    *(('cached', value, 'cached must be a bool') for value in INVALID[:-2] + [None, 0.0, 1.0]),
    *((field, value, f'{field} must be {domain} or null')
      for field, domain in [('tier', 'local, flash, pro'), ('mode', 'full, hint')]
      for value in INVALID + [0.0, SECRET]),
])
def test_invalid_controls_fail_before_display(field, value, message, mode, model):
    response = completion({field: value, "trace": [{"text": SECRET}]})
    with pytest.raises(ValueError) as caught:
        ask(response, mode, model)
    assert str(caught.value) == f"Invalid proxy response: {message}"
    assert SECRET not in str(caught.value)
    assert caught.value.__cause__ is None


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("cached", [True, False])
@pytest.mark.parametrize("tier", [None, "local", "flash", "pro"])
def test_valid_controls_render_without_coercion(mode, cached, tier):
    result = ask(completion(UserDict(cached=cached, tier=tier, mode=mode)), mode)
    assert result["cached"] is cached and result["tier"] == tier
    assert ("Cache hit" in format_tier_badge(result["tier"], cached=result["cached"])) is cached
    assert f"**Chế độ** {mode}" in format_metrics_markdown(result)


@pytest.mark.parametrize("router", [None, {}, {"mode": None}, {"tier": None, "mode": None}])
@pytest.mark.parametrize("mode", ["full", "hint"])
def test_missing_and_null_optional_controls(router, mode):
    result = ask(completion(router), mode)
    assert result["tier"] is None
    assert result["cached"] is False
    assert result["mode"] == mode


@pytest.mark.parametrize("tier", ["local", "flash", "pro", None])
def test_absent_tier_falls_back_to_response_model(tier):
    assert ask(completion({}, model=tier))["tier"] == tier


@pytest.mark.parametrize("value", INVALID + ["auto", SECRET])
def test_selected_model_fallback_is_validated(value):
    with pytest.raises(ValueError, match="^Invalid proxy response: tier must be local, flash, pro or null$"):
        ask(completion({}, model=value))


@pytest.mark.parametrize("tier", [None, "local", "flash", "pro"])
@pytest.mark.parametrize("model", ["auto", SECRET, {"private": SECRET}])
def test_explicit_tier_suppresses_unused_model_fallback(tier, model):
    assert ask(completion({"tier": tier}, model=model))["tier"] == tier


@pytest.mark.parametrize("requested", ["full", "hint"])
@pytest.mark.parametrize("reported", [None, "full", "hint"])
def test_hint_protection_is_monotonic(requested, reported):
    trace = [{"step": "solve", "tier": "pro", "text": SECRET, "parsed": {"answer": SECRET}}]
    result = ask(completion({"mode": reported, "trace": trace}), requested)
    hint = requested == "hint" or reported == "hint"
    assert result["mode"] == ("hint" if hint else "full")
    assert result["trace"] == ([{"step": "solve", "tier": "pro"}] if hint else trace)


@pytest.mark.parametrize("mode", ["full", "hint"])
def test_compare_uses_same_strict_boundary(mode):
    def transport(method, path, payload):
        return completion({"tier": "pro", "mode": mode,
                           "cached": "false" if payload["model"] == "auto" else False})
    with pytest.raises(ValueError, match="^Invalid proxy response: cached must be a bool$"):
        ProxyDemoClient(transport=transport).compare_auto_vs_pro("Question", mode=mode)
