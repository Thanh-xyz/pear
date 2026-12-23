"""AP441: metadata container equivalence; injected synthetic clients only."""
from collections import UserDict
import json
from types import MappingProxyType, SimpleNamespace
from unittest.mock import Mock

import pytest

from src.chains.chain import run_chain


TOKENS = ("input_tokens", "output_tokens", "thinking_tokens")
TEXTS = [
    '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}',
    "Đáp án: 2",
    '{"hop_le":true}',
    "Em hãy thử cộng hai số nhé.",
]
CASES = [("C0", 0), ("C1", 0)] + [("C3-mix", i) for i in range(4)]
FLAGS = [
    {"usage_missing": True},
    {"prior_attempt_usage_unknown": True},
    {"usage_missing": True, "prior_attempt_usage_unknown": True},
    {"usage_missing": False, "prior_attempt_usage_unknown": False},
    {},
    # Preserve the existing exact-True rule, not generic truthiness.
    {"usage_missing": 1, "prior_attempt_usage_unknown": "true"},
]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP441 forbids network/default clients")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def execute(config, index, extra, envelope, measured):
    texts = [TEXTS[1]] if config in ("C0", "C1") else TEXTS
    replies = [envelope(text=text, input_tokens=measured, output_tokens=measured,
                        thinking_tokens=measured, cost_usd=0 if measured == 0 else 0.02,
                        latency_s=0.5, extra=extra if i == index else {})
               for i, text in enumerate(texts)]
    factory = Mock(return_value=Mock(generate=Mock(side_effect=replies)))
    result = run_chain("1+1", config=config, client_factory=factory)
    assert result.total_calls == factory.return_value.generate.call_count == len(texts)
    json.dumps(result.to_dict(), allow_nan=False)
    return result, factory


@pytest.mark.parametrize("config,index", CASES)
@pytest.mark.parametrize("container", [dict, UserDict, MappingProxyType])
@pytest.mark.parametrize("flags", FLAGS)
@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
@pytest.mark.parametrize("measured", [0, 7])
def test_mapping_flags_match_dict_without_changing_content(
    config, index, container, flags, envelope, measured,
):
    backing = dict(flags)
    metadata = container(backing)
    before = dict(metadata)
    baseline, baseline_factory = execute(config, index, dict(flags), envelope, measured)
    result, factory = execute(config, index, metadata, envelope, measured)
    assert dict(metadata) == before == backing == flags
    # Includes every trace, content/verdict, latency and usage field.
    assert result.to_dict() == baseline.to_dict()
    assert factory.call_args_list == baseline_factory.call_args_list
    assert factory.return_value.generate.call_args_list == baseline_factory.return_value.generate.call_args_list
    trace = result.traces[index]
    missing = flags.get("usage_missing") is True
    unknown = missing or flags.get("prior_attempt_usage_unknown") is True
    assert trace.cost_usd == (None if unknown else (0 if measured == 0 else 0.02))
    assert result.cost_usd == (None if unknown else pytest.approx(result.total_calls * trace.cost_usd))
    for name in TOKENS:
        assert getattr(trace, name) == (None if missing else measured)
        assert getattr(result, name) == (None if missing else result.total_calls * measured)
    assert trace.latency_s == 0.5
    assert result.latency_s == result.total_calls * 0.5
    assert result.final_text == (TEXTS[1] if config in ("C0", "C1") else TEXTS[-1])
    assert result.verify_passed is (None if config in ("C0", "C1") else True)


@pytest.mark.parametrize("config,index", CASES)
@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
@pytest.mark.parametrize("extra", [None, [], [("usage_missing", True)], "usage_missing", 1,
                                  SimpleNamespace(usage_missing=True)])
def test_non_mapping_metadata_retains_existing_ignore_contract(config, index, envelope, extra):
    result, factory = execute(config, index, extra, envelope, 7)
    baseline, baseline_factory = execute(config, index, {}, envelope, 7)
    assert result.to_dict() == baseline.to_dict()
    assert factory.call_args_list == baseline_factory.call_args_list
    assert factory.return_value.generate.call_args_list == baseline_factory.return_value.generate.call_args_list
