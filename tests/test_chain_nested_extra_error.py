"""AP463: nested explicit error markers, injected clients only."""
from collections import UserDict
import json
from types import MappingProxyType, SimpleNamespace
from unittest.mock import Mock

import pytest

from src.chains.chain import run_chain


SECRET = "PRIVATE_SENTINEL_AP463"
TEXTS = [
    '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}',
    "Đáp án: 2", '{"hop_le":true}', "Gợi ý đã kiểm tra",
]
CASES = [(c, i) for c in ("C2", "C2-mix") for i in range(3)] + [
    (c, i) for c in ("C3", "C3-mix") for i in range(4)
] + [("C0", 0), ("C1", 0)]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP463 forbids network/default clients")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def execute(config, index, extra, envelope, *, stop, top_error=None):
    texts = [TEXTS[1]] if config in ("C0", "C1") else TEXTS[:3 if config.startswith("C2") else 4]
    if stop:
        texts = texts[:index + 1]
    responses = [envelope(text=text, input_tokens=7, output_tokens=3,
                          thinking_tokens=1, cost_usd=0.02, latency_s=0.5,
                          error=top_error if i == index else None,
                          extra=extra if i == index else {})
                 for i, text in enumerate(texts)]
    client = Mock(generate=Mock(side_effect=responses))
    result = run_chain("1+1", config=config, max_verify_retries=2,
                       client_factory=lambda tier: client)
    assert client.generate.call_count == result.total_calls == len(responses)
    assert SECRET not in json.dumps(result.to_dict(), allow_nan=False)
    return result


@pytest.mark.parametrize("config,index", CASES)
@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
@pytest.mark.parametrize("container", [dict, MappingProxyType])
@pytest.mark.parametrize("marker", [True, SECRET, " ", {"message": SECRET},
                                   MappingProxyType({"message": SECRET}),
                                   UserDict(message=SECRET)])
def test_explicit_marker_blocks_step(config, index, envelope, container, marker):
    metadata = container({"error": marker})
    result = execute(config, index, metadata, envelope, stop=True)
    trace = result.traces[-1]
    assert trace.error == f"{trace.step}_extra_error"
    assert trace.parsed_json is None
    assert result.tutor_mode is None
    assert result.verify_passed is (True if index == 3 else None)
    if index in (0, 1, 3):
        assert result.final_text is None
    elif config.startswith("C3"):
        assert result.final_text != TEXTS[1]  # existing safe Tutor refusal
    assert metadata["error"] is marker
    for field, value in [("input_tokens", 7), ("output_tokens", 3),
                         ("thinking_tokens", 1), ("cost_usd", 0.02), ("latency_s", 0.5)]:
        assert getattr(trace, field) == value
        assert getattr(result, field) == pytest.approx(value * (index + 1))


@pytest.mark.parametrize("config,index", CASES)
@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
@pytest.mark.parametrize("container", [dict, MappingProxyType])
@pytest.mark.parametrize("flags", [{}, {"error": None}, {"error": False},
                                  {"error": ""}, {"error": {}},
                                  {"error": MappingProxyType({})},
                                  {"usage_missing": True}])
def test_non_markers_do_not_infer_failure(config, index, envelope, container, flags):
    result = execute(config, index, container(flags), envelope, stop=False)
    assert all(t.error is None for t in result.traces)
    expected = TEXTS[1] if config in ("C0", "C1") or config.startswith("C2") else TEXTS[-1]
    assert result.final_text == expected
    if flags.get("usage_missing"):
        assert result.input_tokens is result.output_tokens is result.thinking_tokens is result.cost_usd is None


@pytest.mark.parametrize("flag", ["usage_missing", "prior_attempt_usage_unknown"])
@pytest.mark.parametrize("container", [dict, MappingProxyType])
def test_nested_failure_keeps_unknown_usage_contract(flag, container):
    result = execute("C3", 2, container({"error": True, flag: True}), dict, stop=True)
    trace = result.traces[-1]
    assert trace.error == "verify_extra_error"
    assert trace.cost_usd is result.cost_usd is None
    assert trace.latency_s == 0.5
    assert result.latency_s == 1.5
    for field in ("input_tokens", "output_tokens", "thinking_tokens"):
        assert (getattr(trace, field) is None) == (flag == "usage_missing")
        assert (getattr(result, field) is None) == (flag == "usage_missing")


@pytest.mark.parametrize("top_error,expected", [("timeout", "timeout"), (False, "analyze_invalid_error"),
                                                (SECRET + " sensitive", "analyze_response_error")])
def test_top_level_error_contract_has_precedence(top_error, expected):
    result = execute("C3", 0, {"error": SECRET}, dict, stop=True, top_error=top_error)
    assert result.traces[0].error == expected
