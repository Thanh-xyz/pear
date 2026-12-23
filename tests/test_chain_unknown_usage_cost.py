"""AP393: partial provider measurements never imply complete spend (offline)."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from proxy import ProxyPipeline, RequestStore
from src.chains.chain import run_chain


TOKENS = ("input_tokens", "output_tokens", "thinking_tokens")
TEXTS = [
    '{"dang_bai":"cộng","kien_thuc":["cộng"],"ke_hoach":["tính"]}',
    "Đáp án: 2",
    '{"hop_le":true}',
    "Em hãy thử cộng hai số nhé.",
]


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("AP393 uses injected clients only; network forbidden")
    monkeypatch.setattr("src.chains.chain._default_client_factory", forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("socket.getaddrinfo", forbidden)


def responses(config, envelope, index=None, extra=None, measured=7):
    texts = [TEXTS[1]] if config in ("C0", "C1") else TEXTS
    replies = [dict(text=text, input_tokens=measured, output_tokens=measured,
                    thinking_tokens=measured, cost_usd=0.02, latency_s=0.5)
               for text in texts]
    if index is not None:
        replies[index].update(extra=extra, cost_usd=0 if measured == 0 else 0.02)
    return [envelope(**reply) for reply in replies]


def factory_for(replies):
    return Mock(return_value=Mock(generate=Mock(side_effect=replies)))


CASES = [("C3-mix", i, step) for i, step in enumerate(("analyze", "solve", "verify", "tutor"))]
CASES += [("C0", 0, "solve_zero_shot"), ("C1", 0, "solve_cot")]


@pytest.mark.parametrize("config,index,step", CASES)
@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
@pytest.mark.parametrize("flag", ["usage_missing", "prior_attempt_usage_unknown", "both"])
@pytest.mark.parametrize("measured", [0, 7])
def test_unknown_spend_at_each_step_preserves_behavior(config, index, step, envelope, flag, measured):
    extra = ({"usage_missing": True, "prior_attempt_usage_unknown": True}
             if flag == "both" else {flag: True})
    replies = responses(config, envelope, index, extra, measured)
    factory = factory_for(replies)
    result = run_chain("1+1", config=config, client_factory=factory)
    baseline_factory = factory_for(responses(config, envelope, measured=measured))
    baseline = run_chain("1+1", config=config, client_factory=baseline_factory)
    trace = result.traces[index]
    assert trace.step == step
    assert trace.cost_usd is result.cost_usd is None
    for name in TOKENS:
        if extra.get("usage_missing"):
            assert getattr(trace, name) is getattr(result, name) is None
        else:
            assert getattr(trace, name) == measured
            assert getattr(result, name) == len(replies) * measured
    assert trace.latency_s == 0.5
    assert result.latency_s == len(replies) * 0.5
    assert result.total_calls == factory.return_value.generate.call_count == len(replies)
    assert factory.call_args_list == baseline_factory.call_args_list
    assert factory.return_value.generate.call_args_list == baseline_factory.return_value.generate.call_args_list
    for name in ("final_text", "solved_text", "verify_passed", "verify_loops", "tutor_mode"):
        assert getattr(result, name) == getattr(baseline, name)
    for actual, expected in zip(result.traces, baseline.traces):
        for name in ("step", "tier", "attempt", "text", "parsed_json", "error"):
            assert getattr(actual, name) == getattr(expected, name)
    json.dumps(result.to_dict(), allow_nan=False)


@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
@pytest.mark.parametrize("config", ["C0", "C1", "C3-mix"])
@pytest.mark.parametrize("extra", [None, {}, {"usage_missing": False, "prior_attempt_usage_unknown": False}])
def test_known_costs_still_sum(config, envelope, extra):
    factory = factory_for(responses(config, envelope, 0, extra))
    result = run_chain("1+1", config=config, client_factory=factory)
    assert result.cost_usd == pytest.approx(result.total_calls * 0.02)
    assert result.input_tokens == result.total_calls * 7
    assert all(t.cost_usd == 0.02 for t in result.traces)


@pytest.mark.parametrize("index", range(4))
@pytest.mark.parametrize("envelope", [dict, SimpleNamespace])
@pytest.mark.parametrize("flag", [None, "usage_missing", "prior_attempt_usage_unknown"])
def test_proxy_chain_and_store_preserve_unknown(tmp_path, index, envelope, flag):
    extra = {flag: True} if flag else {}
    factory = factory_for(responses("C3-mix", envelope, index, extra))
    with RequestStore(tmp_path / "requests.db") as store:
        result = ProxyPipeline(client_factory=factory, store=store, enable_cache=False,
                               pro_chain_config="C3-mix").answer("1+1", force_tier="pro")
        assert result["answer"] == TEXTS[-1] and result["error"] is None
        assert len(result["trace"]) == factory.return_value.generate.call_count == 4
        assert [t["step"] for t in result["trace"]] == ["analyze", "solve", "verify", "tutor"]
        assert result["trace"][2]["parsed_json"] == {"hop_le": True}
        if flag:
            assert result["cost_usd"] is result["trace"][index]["cost_usd"] is None
        else:
            assert result["cost_usd"] == pytest.approx(0.08)
        for name in ("tokens_in", "tokens_out", "thinking_tokens"):
            assert result[name] == (None if flag == "usage_missing" else 28)
        assert result["trace"][index]["latency_s"] == 0.5
        assert store._db.execute("SELECT cost FROM requests").fetchone() == (result["cost_usd"],)
        json.dumps(result, allow_nan=False)
