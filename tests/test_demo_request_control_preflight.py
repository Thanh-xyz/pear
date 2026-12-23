"""AP512 request controls: synthetic transport, no HTTP, server or Gradio."""
import socket
from unittest.mock import Mock, call

import numpy as np
import pytest

import demo.app as app
from demo import ProxyDemoClient


QUESTION = "  Tính 2 + 3.\n"
ERRORS = {
    "question": "question must be a non-empty string",
    "mode": "mode must be one of ('full', 'hint')",
    "model": "model must be one of ('auto', 'local', 'flash', 'pro')",
}


class NoInspection:
    def __str__(self):
        raise AssertionError("must not coerce request controls")

    def __eq__(self, other):
        raise AssertionError("must not compare non-string controls")

    def __bool__(self):
        raise AssertionError("must not inspect non-string truthiness")


INVALID = [None, True, False, 0, 1, 1.5, complex(1, 2), [], ["full"],
           {}, {"model": "pro"}, set(), {"hint"}, ("full",), b"full",
           np.array(["full", "hint"]), np.array([1, 2]), NoInspection()]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    spies = []
    for module, name in [(ProxyDemoClient, "_http"), (socket, "socket"),
                         (socket, "create_connection"), (socket, "getaddrinfo")]:
        spy = Mock(side_effect=AssertionError("HTTP/network forbidden"))
        monkeypatch.setattr(module, name, spy)
        spies.append(spy)
    yield
    for spy in spies:
        spy.assert_not_called()


@pytest.mark.parametrize("value", INVALID, ids=lambda value: type(value).__name__)
@pytest.mark.parametrize("field", ["question", "mode", "model"])
def test_nonstring_ask_controls_fail_before_transport(field, value):
    transport = Mock(side_effect=AssertionError("transport forbidden"))
    kwargs = {"question": QUESTION, field: value}
    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(transport=transport).ask(**kwargs)
    assert str(caught.value) == ERRORS[field]
    transport.assert_not_called()


@pytest.mark.parametrize("field,value", [
    ("question", ""), ("question", " \n\t"),
    *((field, value) for field in ("mode", "model")
      for value in ("", "FULL", " full", "hint ", "Auto", "other")),
])
def test_invalid_strings_are_not_normalized_or_aliased(field, value):
    transport = Mock(side_effect=AssertionError("transport forbidden"))
    with pytest.raises(ValueError) as caught:
        ProxyDemoClient(transport=transport).ask(**{"question": QUESTION, field: value})
    assert str(caught.value) == ERRORS[field]
    transport.assert_not_called()


@pytest.mark.parametrize("field,value", [
    *((field, value) for field in ("question", "mode") for value in INVALID),
    ("question", ""), ("question", " \n\t"), ("mode", "FULL"), ("mode", " hint"),
])
def test_compare_preflight_precedes_executor_and_branch_submission(field, value, monkeypatch):
    executor = Mock(side_effect=AssertionError("executor forbidden"))
    monkeypatch.setattr(app, "ThreadPoolExecutor", executor)
    transport = Mock(side_effect=AssertionError("transport forbidden"))
    client = ProxyDemoClient(transport=transport)
    ask = Mock(side_effect=AssertionError("branch forbidden"))
    monkeypatch.setattr(client, "ask", ask)
    with pytest.raises(ValueError) as caught:
        client.compare_auto_vs_pro(**{"question": QUESTION, field: value})
    assert str(caught.value) == ERRORS[field]
    executor.assert_not_called()
    ask.assert_not_called()
    transport.assert_not_called()


def completion(model):
    return {
        "choices": [{"message": {"role": "assistant", "content": model}}],
        "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
        "x_router": {
            "tier": "flash" if model == "auto" else model,
            "mode": "full", "cached": False,
            "cost_usd": 0.01 if model == "auto" else 0.04,
            "latency_ms": 120 if model == "auto" else 305,
            "trace": [{"step": "solve", "text": "PRIVATE_TRACE_AP512"}],
        },
    }


@pytest.mark.parametrize("mode", ["full", "hint"])
@pytest.mark.parametrize("model", ["auto", "local", "flash", "pro"])
def test_valid_ask_matrix_preserves_payload_result_and_hint(mode, model):
    transport = Mock(return_value=completion(model))
    result = ProxyDemoClient(transport=transport).ask(QUESTION, mode=mode, model=model)
    transport.assert_called_once_with("POST", "/v1/chat/completions", {
        "model": model, "mode": mode,
        "messages": [{"role": "user", "content": QUESTION}],
    })
    assert result["answer"] == model
    assert result["tier"] == ("flash" if model == "auto" else model)
    assert result["mode"] == mode
    assert result["usage"] == {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}
    assert result["trace"] == ([{"step": "solve"}] if mode == "hint" else
                               [{"step": "solve", "text": "PRIVATE_TRACE_AP512"}])


@pytest.mark.parametrize("mode", ["full", "hint"])
def test_valid_compare_preserves_payloads_differences_and_hint(mode):
    transport = Mock(side_effect=lambda method, path, payload: completion(payload["model"]))
    result = ProxyDemoClient(transport=transport).compare_auto_vs_pro(QUESTION, mode=mode)
    assert transport.call_count == 2
    transport.assert_has_calls([
        call("POST", "/v1/chat/completions", {
            "model": model, "mode": mode,
            "messages": [{"role": "user", "content": QUESTION}],
        }) for model in ("auto", "pro")
    ], any_order=True)
    for model in ("auto", "pro"):
        assert result[model]["answer"] == model
        assert result[model]["mode"] == mode
        assert ("PRIVATE_TRACE_AP512" in repr(result[model]["trace"])) is (mode == "full")
    assert result["cost_saved_usd"] == pytest.approx(0.03)
    assert result["cost_saved_pct"] == pytest.approx(75)
    assert result["latency_diff_ms"] == 185
