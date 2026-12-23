"""Token counters at the demo boundary: fake transport only, never float coercion."""
from collections import UserDict
import socket

import pytest

from demo import ProxyDemoClient, format_metrics_markdown


FIELDS = ("prompt_tokens", "completion_tokens", "total_tokens")
VALID = [0, 1, 27, 2**53 + 1, 10**400]


class Unprintable:
    def __str__(self):
        raise AssertionError("must not stringify an invalid token counter")

    def __repr__(self):
        raise AssertionError("must not repr an invalid token counter")


INVALID = [None, True, False, -1, -(10**400), 0.0, 1.0, 1.5,
           float("nan"), float("inf"), -float("inf"), "0", "1", "",
           [], [1], {}, UserDict(value=1), Unprintable()]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("network/default HTTP forbidden")
    monkeypatch.setattr(ProxyDemoClient, "_http", forbidden)
    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, forbidden)


def ask(extra):
    response = {"choices": [{"message": {"content": "public answer"}}],
                "model": "flash", **extra}

    def transport(method, path, payload):
        assert (method, path) == ("POST", "/v1/chat/completions")
        assert payload["messages"] == [{"role": "user", "content": "question"}]
        return response

    return ProxyDemoClient(transport=transport).ask("question")


def token_line(result):
    return format_metrics_markdown(result).split("\n\n")[1]


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value", INVALID, ids=[f"invalid-{i}" for i in range(len(INVALID))])
def test_invalid_counter_is_unknown_in_client_and_direct_formatter(field, value):
    usage = UserDict(dict.fromkeys(FIELDS, 7))
    usage[field] = value
    result = ask({"usage": usage})
    assert result["usage"][field] is None
    assert usage[field] is value  # Do not mutate the transport response.
    for other in set(FIELDS) - {field}:
        assert type(result["usage"][other]) is int
        assert result["usage"][other] == 7
    assert token_line(result) == token_line({"usage": usage})
    assert token_line(result).count("unknown") == 1
    assert result["answer"] == "public answer"
    assert (result["tier"], result["mode"], result["cached"]) == ("flash", "full", False)


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value", VALID)
def test_valid_integer_is_exact_in_client_and_formatter(field, value):
    usage = {field: value}
    result = ask({"usage": usage})
    assert type(result["usage"][field]) is int
    assert result["usage"][field] == value
    assert str(value) in token_line(result)
    assert token_line(result) == token_line({"usage": usage})
    assert usage == {field: value}


@pytest.mark.parametrize("extra", [{}, {"usage": None}, {"usage": {}},
                                   {"usage": dict.fromkeys(FIELDS)}])
def test_missing_or_null_counters_remain_unknown(extra):
    result = ask(extra)
    assert result["usage"] == dict.fromkeys(FIELDS)
    assert token_line(result) == "**Token** vào unknown · ra unknown · tổng unknown"


@pytest.mark.parametrize("total", [{}, {"total_tokens": None}, {"total_tokens": True}])
def test_unknown_total_is_not_inferred(total):
    result = ask({"usage": {"prompt_tokens": 12, "completion_tokens": 8, **total}})
    assert result["usage"] == {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": None}
    assert token_line(result) == "**Token** vào 12 · ra 8 · tổng unknown"


@pytest.mark.parametrize("usage", INVALID, ids=[f"container-{i}" for i in range(len(INVALID))])
def test_direct_formatter_handles_malformed_usage_container(usage):
    assert token_line({"usage": usage}) == "**Token** vào unknown · ra unknown · tổng unknown"


def test_exact_mixed_large_counters_keep_server_total_and_extra_fields():
    usage = UserDict(prompt_tokens=2**53 + 1, completion_tokens=10**400,
                     total_tokens=1, extra=None)
    result = ask({"usage": usage})
    assert result["usage"] == usage
    assert result["usage"] is not usage
    assert token_line(result) == (
        f"**Token** vào {2**53 + 1} · ra {10**400} · tổng 1")
