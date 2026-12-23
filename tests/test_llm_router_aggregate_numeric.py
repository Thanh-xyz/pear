"""Offline regressions for finite observations whose intermediate sums overflow."""
from copy import deepcopy
from decimal import Decimal, localcontext
import json
import math
import sys
import warnings
from unittest.mock import Mock

import pytest

from src.routers.llm_router import LLMRouter


MAX = sys.float_info.max


def make_router(costs, latencies):
    factory = Mock()
    factory.return_value.generate.side_effect = [
        {"text": '{"difficulty": 1}', "cost_usd": cost, "latency_s": latency}
        for cost, latency in zip(costs, latencies, strict=True)
    ]
    router = LLMRouter(client_factory=factory, examples=())
    assert router.route(["Q"] * len(costs), 0.5) == [0] * len(costs)
    return router, factory


@pytest.mark.parametrize("costs", [[MAX, MAX], [MAX, MAX, None], [MAX, MAX / 2]])
def test_cost_overflow_fails_closed_even_with_unknown_calls(costs):
    router, factory = make_router(costs, [0.0] * len(costs))
    before = deepcopy(router.telemetry)
    for _ in range(2):
        with warnings.catch_warnings():
            warnings.simplefilter("error", RuntimeWarning)
            with pytest.raises(ValueError, match="known_router_cost_usd.*overflow"):
                router.telemetry_summary()
        assert router.telemetry == before
        assert factory.return_value.generate.call_count == len(costs)
    router.reset_telemetry()
    assert router.telemetry_summary()["n_calls"] == 0
    assert router.telemetry_summary()["known_router_cost_usd"] is None


@pytest.mark.parametrize("latencies", [
    [MAX, MAX], [MAX] * 5, [0.0, MAX], [0.0, MAX, MAX],
    [MAX / 2, MAX, None, 0.0], [MAX, 1e-300, 0.0, MAX / 4],
])
def test_latency_aggregates_are_finite_and_match_decimal_reference(latencies):
    router, factory = make_router([0.0] * len(latencies), latencies)
    before = deepcopy(router.telemetry)
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        summary = router.telemetry_summary()
    with localcontext() as ctx:
        ctx.prec = 100
        observed = sorted(Decimal.from_float(v) for v in latencies if v is not None)
        expected_mean = float(sum(observed) / len(observed))
        assert summary["mean_router_latency_s"] == pytest.approx(expected_mean)
        for q in (50, 95):
            position = Decimal(len(observed) - 1) * Decimal(q) / 100
            lower = int(position)
            upper = min(lower + 1, len(observed) - 1)
            expected = float(observed[lower] + (observed[upper] - observed[lower]) * (position - lower))
            assert summary[f"p{q}_router_latency_s"] == pytest.approx(expected)
    json.dumps(summary, allow_nan=False)
    assert router.telemetry == before
    assert router.telemetry_summary() == summary
    assert factory.return_value.generate.call_count == len(latencies)


@pytest.mark.parametrize("costs, latencies, known, total, missing, mean", [
    ([], [], None, None, 0, None),
    ([None, None], [None, None], None, None, 2, None),
    ([None, 0.0], [None, 0.0], 0.0, None, 1, 0.0),
    ([0.0, 0.0], [0.0, 0.0], 0.0, 0.0, 0, 0.0),
    ([MAX / 4, MAX / 4], [None, None], MAX / 2, MAX / 2, 0, None),
    ([MAX, 0.0], [None, None], MAX, MAX, 0, None),
])
def test_missing_zero_and_representable_totals(costs, latencies, known, total, missing, mean):
    router, _ = make_router(costs, latencies)
    summary = router.telemetry_summary()
    assert summary["n_calls"] == len(costs)
    assert summary["known_router_cost_usd"] == known
    assert summary["total_router_cost_usd"] == total
    assert summary["unknown_cost_calls"] == missing
    assert summary["mean_router_latency_s"] == mean
    assert summary["n_parse_errors"] == summary["n_client_errors"] == 0
    assert all(value is None or math.isfinite(value)
               for key, value in summary.items() if key != "difficulty_counts")
    json.dumps(summary, allow_nan=False)


def test_large_latency_does_not_change_error_counters_or_dispatch_on_reset():
    factory = Mock()
    factory.return_value.generate.side_effect = [
        {"text": "invalid", "cost_usd": 0.0, "latency_s": MAX},
        {"error": "upstream", "cost_usd": 0.0, "latency_s": MAX},
        TimeoutError(),
    ]
    router = LLMRouter(client_factory=factory, examples=())
    assert router.route(["A", "B", "C"], 0.0) == [2, 2, 2]
    before = deepcopy(router.telemetry)
    summary = router.telemetry_summary()
    assert summary["n_calls"] == 3
    assert summary["n_parse_errors"] == 1
    assert summary["n_client_errors"] == 2
    assert summary["difficulty_counts"] == {}
    assert summary["unknown_cost_calls"] == 1
    assert summary["total_router_cost_usd"] is None
    assert summary["known_router_cost_usd"] == 0.0
    assert summary["mean_router_latency_s"] == MAX
    assert router.telemetry == before
    router.reset_telemetry()
    assert router.telemetry == []
    assert router.telemetry_summary()["n_calls"] == 0
    assert factory.return_value.generate.call_count == 3
