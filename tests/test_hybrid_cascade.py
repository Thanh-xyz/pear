"""Deterministic, network-free execution/telemetry contract tests."""
import json
import sys
from unittest.mock import Mock

import numpy as np
import pytest

from src.routers.base import ConstantRouter
from src.routers.cascade import run_self_verify_cascade, simulate_cascade_on_logs
from src.routers.hybrid_cascade import run_hybrid_cascade


def execute(tier=2, **kwargs):
    options = dict(router=ConstantRouter(tier), prompt="question", threshold=.5,
                   generate_fn=Mock(return_value=("answer", {"latency_s": 2, "cost_usd": .1})),
                   cascade_fn=Mock(), clock=Mock(side_effect=[10., 10.25]))
    options.update(kwargs)
    return run_hybrid_cascade(**options)


def test_direct_pro_exact_dispatch_and_trace():
    events = []
    router = Mock()
    router.route.side_effect = lambda *a, **kw: events.append("route") or [np.int64(2)]
    gen = Mock(side_effect=lambda **kw: events.append(kw["tier"]) or
               ("answer", {"latency_s": 2, "cost_usd": .1, "usage": {"output_tokens": 4}}))
    cascade = Mock(side_effect=AssertionError("must bypass cascade"))
    result = execute(router=router, generate_fn=gen, cascade_fn=cascade)
    assert events == ["route", "pro"]
    gen.assert_called_once_with(tier="pro", prompt="question")
    cascade.assert_not_called()
    router.route.assert_called_once_with(["question"], threshold=.5)
    assert result["tiers_invoked"] == ["pro"] and result["calls_count"] == 1
    assert result["model_latency_s"] == 2 and result["latency_s"] == 2.25
    assert result["router_latency_s"] == .25 and result["cost_usd"] == .1
    assert result["trace"]["predictive"]["tier"] == 2
    assert result["trace"]["execution_branch"] == "direct_pro"
    assert result["trace"]["model_steps"][0]["usage"] == {"output_tokens": 4}


@pytest.mark.parametrize("tier", [0, 1])
@pytest.mark.parametrize("accept_at", ["local", "flash", "pro"])
def test_cascade_success_and_escalation(tier, accept_at):
    events = []
    def generate(*, tier, prompt):
        events.append(tier)
        response = "CÓ" if tier == accept_at else "KHÔNG"
        return response, {"latency_s": 1, "cost_usd": .01}
    cascade = Mock(wraps=run_self_verify_cascade)
    result = execute(tier, generate_fn=generate, cascade_fn=cascade)
    expected = {"local": ["local", "local"],
                "flash": ["local", "local", "flash", "flash"],
                "pro": ["local", "local", "flash", "flash", "pro"]}[accept_at]
    assert events == result["tiers_invoked"] == expected
    cascade.assert_called_once_with(generate, "question")
    assert result["execution_branch"] == "cascade"
    assert result["final_tier"] == accept_at
    assert result["latency_s"] == len(expected) + .25
    assert result["cost_usd"] == pytest.approx(.01 * len(expected))


def test_callback_totals_not_added_twice_or_mutated():
    payload = {"answer": "ok", "final_tier": "flash", "latency_s": 999,
               "cost_usd": 999, "calls_count": 999,
               "trace": [{"tier": "local", "latency_s": 2, "cost_usd": .1},
                         {"tier": "flash", "latency_s": 3, "cost_usd": .2}]}
    result = execute(0, cascade_fn=lambda *_: payload)
    assert result["model_latency_s"] == 5 and result["latency_s"] == 5.25
    assert result["cost_usd"] == pytest.approx(.3) and result["calls_count"] == 2
    assert payload["latency_s"] == 999


@pytest.mark.parametrize("meta", [None, {}, {"latency_s": None, "cost_usd": None},
                                  {"latency_s": float("nan"), "cost_usd": -1},
                                  {"latency_s": True, "cost_usd": "unknown"}])
def test_unknown_telemetry(meta):
    result = execute(generate_fn=Mock(return_value=(None, meta)))
    assert result["answer"] is None
    assert result["model_latency_s"] is None and result["latency_s"] is None
    assert result["cost_usd"] is None and result["router_latency_s"] == .25


def test_partial_unknown_cascade_and_real_zero():
    cascade = lambda *_: {"answer": "ok", "final_tier": "flash", "trace": [
        {"tier": "local", "latency_s": 0, "cost_usd": 0}, {"tier": "flash"}]}
    result = execute(1, cascade_fn=cascade)
    assert result["latency_s"] is None and result["cost_usd"] is None
    assert result["trace"]["model_steps"][0]["latency_s"] == 0
    result = execute(generate_fn=lambda **_: ("ok", {"latency_s": 0, "cost_usd": 0}))
    assert result["latency_s"] == .25 and result["cost_usd"] == 0


@pytest.mark.parametrize("tier", [0, 1])
@pytest.mark.parametrize("field", ["latency_s", "cost_usd"])
def test_finite_step_sum_overflow_is_unknown_without_changing_dispatch(tier, field):
    steps = [{"tier": name, "latency_s": 1., "cost_usd": .1,
              field: sys.float_info.max} for name in ("local", "flash", "pro")]
    payload = {"answer": "unchanged", "final_tier": "pro", "trace": steps,
               "latency_s": 123., "cost_usd": 456.}
    callback, gen = Mock(return_value=payload), Mock()
    result = execute(tier, generate_fn=gen, cascade_fn=callback)
    callback.assert_called_once_with(gen, "question")
    gen.assert_not_called()
    assert result["answer"] == "unchanged" and result["final_tier"] == "pro"
    assert result["predictive_tier"] == tier and result["execution_branch"] == "cascade"
    assert result["tiers_invoked"] == ["local", "flash", "pro"]
    assert result["calls_count"] == 3
    assert result["trace"]["model_steps"] == steps
    assert payload["latency_s"] == 123. and payload["cost_usd"] == 456.
    if field == "latency_s":
        assert result["model_latency_s"] is None and result["latency_s"] is None
        assert result["cost_usd"] == pytest.approx(.3)
    else:
        assert result["cost_usd"] is None
        assert result["model_latency_s"] == 3. and result["latency_s"] == 3.25
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("tier", [0, 1, 2])
def test_router_plus_model_latency_overflow_is_unknown(tier):
    meta = {"latency_s": sys.float_info.max, "cost_usd": 0.}
    gen = Mock(return_value=("unchanged", meta))
    callback = Mock(return_value={"answer": "unchanged", "final_tier": "pro",
                                  "trace": [{"tier": "pro", **meta}]})
    result = execute(tier, generate_fn=gen, cascade_fn=callback,
                     clock=Mock(side_effect=[0., sys.float_info.max]))
    assert gen.call_count == (1 if tier == 2 else 0)
    assert callback.call_count == (0 if tier == 2 else 1)
    assert result["answer"] == "unchanged" and result["final_tier"] == "pro"
    assert result["execution_branch"] == ("direct_pro" if tier == 2 else "cascade")
    assert result["tiers_invoked"] == ["pro"] and result["calls_count"] == 1
    assert result["router_latency_s"] == sys.float_info.max
    assert result["model_latency_s"] == sys.float_info.max
    assert result["latency_s"] is None and result["cost_usd"] == 0.
    json.dumps(result, allow_nan=False)


def test_largest_finite_total_remains_known():
    result = execute(generate_fn=Mock(return_value=("ok", {
        "latency_s": sys.float_info.max, "cost_usd": sys.float_info.max})),
        clock=Mock(side_effect=[0., 0.]))
    assert result["model_latency_s"] == result["latency_s"] == sys.float_info.max
    assert result["cost_usd"] == sys.float_info.max
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("decision", [None, 2, "2", [True], [np.bool_(True)], [2.],
                                     [-1], [3], [], [0, 2], [[2]], {"tier": 2}])
def test_bad_router_output_before_dispatch(decision):
    router, gen, cascade = Mock(), Mock(), Mock()
    router.route.return_value = decision
    with pytest.raises(ValueError):
        execute(router=router, generate_fn=gen, cascade_fn=cascade)
    gen.assert_not_called()
    cascade.assert_not_called()


@pytest.mark.parametrize("options", [{"prompt": None}, {"prompt": " "}, {"prompt": ["q"]},
                                      {"threshold": True}, {"threshold": float("nan")},
                                      {"threshold": 2}, {"router": None},
                                      {"generate_fn": None}, {"cascade_fn": None}])
def test_bad_inputs_before_routing(options):
    router, gen, cascade = Mock(), Mock(), Mock()
    args = dict(router=router, generate_fn=gen, cascade_fn=cascade)
    args.update(options)
    with pytest.raises((ValueError, TypeError)):
        execute(**args)
    router.route.assert_not_called()
    gen.assert_not_called()
    cascade.assert_not_called()


@pytest.mark.parametrize("tier", [0, 2])
def test_callback_error_propagates_no_retry_or_other_branch(tier):
    error = RuntimeError("fixture failure")
    gen, cascade = Mock(side_effect=error), Mock(side_effect=error)
    with pytest.raises(RuntimeError) as exc:
        execute(tier, generate_fn=gen, cascade_fn=cascade)
    assert exc.value is error
    assert gen.call_count == (1 if tier == 2 else 0)
    assert cascade.call_count == (0 if tier == 2 else 1)


def test_router_error_propagates_without_dispatch():
    router, gen, cascade = Mock(), Mock(), Mock()
    router.route.side_effect = RuntimeError("router failure")
    with pytest.raises(RuntimeError):
        execute(router=router, generate_fn=gen, cascade_fn=cascade)
    gen.assert_not_called()
    cascade.assert_not_called()


@pytest.mark.parametrize("ticks", [[2, 1], [0, float("inf")], [None]])
def test_bad_clock_before_dispatch(ticks):
    gen, cascade = Mock(), Mock()
    with pytest.raises(ValueError):
        execute(clock=Mock(side_effect=ticks), generate_fn=gen, cascade_fn=cascade)
    gen.assert_not_called()
    cascade.assert_not_called()


@pytest.mark.parametrize("payload", [None, {}, {"trace": []},
    {"trace": [{"tier": "other"}]},
    {"trace": [{"tier": "local"}], "final_tier": "pro"},
    {"trace": [{"tier": "local"}], "final_tier": "local", "answer": 3}])
def test_malformed_cascade_result_not_success(payload):
    callback = Mock(return_value=payload)
    with pytest.raises(ValueError):
        execute(0, cascade_fn=callback)
    callback.assert_called_once()


def test_direct_pro_is_not_simulator_skip_local_to_flash():
    row = {"gold": "A", "pred_flash": "A", "pred_pro": "A",
           "cost_usd_flash": .1, "cost_usd_pro": .2,
           "latency_s_flash": 3, "latency_s_pro": 5}
    sim = simulate_cascade_on_logs([row], p_local=[.1], p_flash=[.9], tau_skip_local=.5)
    assert sim["tier_invocation_rates"] == {"local": 0., "flash": 1., "pro": 0.}
    assert execute()["tiers_invoked"] == ["pro"]
