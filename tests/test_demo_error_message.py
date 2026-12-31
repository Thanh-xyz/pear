"""Offline regressions for user-facing failures in all Gradio demo tabs."""
from __future__ import annotations

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from demo.app import ProxyTimeoutError, _request_error_message, _timeout_from_environment, build_demo


class _Component:
    instances = []

    def __init__(self, *args, **kwargs):
        self.callback = None
        self.instances.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def change(self, *args, **kwargs):
        pass

    def click(self, fn, **kwargs):
        self.callback = fn


def _fake_gradio():
    _Component.instances.clear()
    return SimpleNamespace(**{name: _Component for name in (
        "Blocks", "Tab", "Dropdown", "Textbox", "Radio", "Button", "Markdown",
        "Accordion", "Row", "Column",
    )})


@pytest.mark.parametrize("raw", ["bad", "", "nan", "inf", "0", "-1"])
def test_invalid_demo_timeout_reports_setting_name(monkeypatch, raw):
    monkeypatch.setenv("DEMO_TIMEOUT_S", raw)
    with pytest.raises(ValueError, match="DEMO_TIMEOUT_S"):
        _timeout_from_environment()


def test_valid_demo_timeout_and_default(monkeypatch):
    monkeypatch.delenv("DEMO_TIMEOUT_S", raising=False)
    assert _timeout_from_environment() == 120
    monkeypatch.setenv("DEMO_TIMEOUT_S", "8.5")
    assert _timeout_from_environment() == 8.5


def test_timeout_message_is_vietnamese_actionable_and_safe():
    message = _request_error_message(ProxyTimeoutError("secret host and body"))
    assert "DEMO_TIMEOUT_S" in message and "quá thời gian" in message
    assert "secret" not in message


@pytest.mark.parametrize("tab", ["ask", "compare", "stats"])
@pytest.mark.parametrize("failure", [RuntimeError("internal transport response secret"), ProxyTimeoutError("secret")])
def test_each_tab_returns_safe_error_instead_of_blank(monkeypatch, tab, failure):
    monkeypatch.setitem(sys.modules, "gradio", _fake_gradio())
    client = Mock()
    for method in ("ask", "compare_auto_vs_pro", "get_stats"):
        getattr(client, method).side_effect = failure
    app = build_demo(client)
    callbacks = [item.callback for item in _Component.instances if item.callback]
    assert len(callbacks) == 3
    callback = callbacks[{"ask": 0, "compare": 1, "stats": 2}[tab]]
    result = callback("Tính 1+1", "full", "auto") if tab == "ask" else (
        callback("Tính 1+1", "full") if tab == "compare" else callback()
    )
    assert result[-1]
    assert "proxy" in result[-1].lower()
    assert "internal transport response secret" not in result[-1]
    if isinstance(failure, ProxyTimeoutError):
        assert "DEMO_TIMEOUT_S" in result[-1]
