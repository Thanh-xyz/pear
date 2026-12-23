"""AP046: synthetic direct-caller numeric contracts; no benchmark execution."""
import json

import numpy as np
import pandas as pd
import pytest

from eval.benchmark_live import bootstrap_ci, summarize_config_records


def summary(records):
    return summarize_config_records(records, config_name="synthetic", n_bootstrap=32)


@pytest.mark.parametrize("value", [np.inf, -np.inf, "1", [], {}, complex(1, 0)])
def test_bootstrap_rejects_malformed_observations(value):
    with pytest.raises(ValueError, match="observations"):
        bootstrap_ci([1, value], stat_fn=np.mean)


@pytest.mark.parametrize("alpha", [True, False, np.bool_(True), np.inf, -np.inf,
                                   np.nan, "0.05", None, 0, 1, []])
def test_bootstrap_rejects_invalid_alpha_even_when_empty(alpha):
    with pytest.raises(ValueError, match="alpha"):
        bootstrap_ci([], stat_fn=np.mean, alpha=alpha)


@pytest.mark.parametrize("estimate", [np.inf, -np.inf, np.nan, None, True, "1", [1]])
@pytest.mark.parametrize("bad_on_resample", [False, True])
def test_bootstrap_undefined_statistic_is_unknown(estimate, bad_on_resample):
    calls = 0

    def statistic(values):
        nonlocal calls
        calls += 1
        return 1.0 if bad_on_resample and calls == 1 else estimate

    assert bootstrap_ci([1, 2], stat_fn=statistic) == (None, None)


@pytest.mark.parametrize("field", ["cost_usd", "latency_ms"])
@pytest.mark.parametrize("value", [True, False, np.bool_(False), "0.1", -0.1,
                                   np.inf, -np.inf, [], {}])
def test_cost_latency_reject_invalid_not_unknown_or_zero(field, value):
    with pytest.raises(ValueError, match="finite nonnegative"):
        summary([{field: value}])


@pytest.mark.parametrize("field", ["correct", "cached"])
@pytest.mark.parametrize("value", [0, 1, "false", np.inf, -1, [], {}])
def test_boolean_fields_do_not_accept_truthiness(field, value):
    with pytest.raises(ValueError, match="boolean"):
        summary([{field: value, "error": "timeout"}])


def test_coverage_missing_spend_and_error_exclusion_strict_json():
    records = [
        {"correct": True, "cost_usd": .01, "latency_ms": 100, "cached": True},
        {"correct": False, "cost_usd": .02, "latency_ms": 300, "cached": False},
        {"correct": True, "error": "timeout", "cost_usd": None, "latency_ms": None},
        {"correct": False, "answer_text": " ", "cost_usd": np.nan, "cached": pd.NA},
        {"correct": pd.NA, "latency_ms": np.nan},
    ]
    result = summary(records)
    assert (result["n_total"], result["n_graded"], result["n_error"]) == (5, 2, 2)
    assert result["accuracy"] == result["cache_hit_rate"] == .5
    assert result["known_cost_usd"] == pytest.approx(.03)
    assert result["unknown_cost_count"] == 3
    assert result["total_cost_usd"] is result["cost_ci95_low"] is result["cost_ci95_high"] is None
    assert (result["n_latency_known"], result["unknown_latency_count"]) == (2, 3)
    assert (result["n_cache_known"], result["unknown_cache_count"]) == (2, 3)
    assert result["latency_ms_p50"] == 200
    assert result["latency_ms_p95"] == 290
    assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_valid_fixture_preserves_seeded_algorithm_and_complete_total():
    values = [1, 2, 4, 8, 16]
    rng = np.random.default_rng(42)
    expected = np.quantile([np.mean(rng.choice(values, size=5, replace=True))
                            for _ in range(32)], [.025, .975])
    assert bootstrap_ci(values, stat_fn=np.mean, n_bootstrap=32) == tuple(expected)
    assert bootstrap_ci([True, False, None, pd.NA, np.nan], stat_fn=np.mean, n_bootstrap=32) == (
        bootstrap_ci([True, False], stat_fn=np.mean, n_bootstrap=32))
    records = [{"correct": np.bool_(True), "cost_usd": np.float64(.01),
                "latency_ms": np.int64(0), "cached": np.bool_(False)}]
    result = summary(records)
    assert result["total_cost_usd"] == result["known_cost_usd"] == .01
    assert result["unknown_cost_count"] == 0
    assert result["accuracy"] == 1.0
    assert result["latency_ms_p50"] == result["cache_hit_rate"] == 0.0
    assert result == summary(records)
    json.dumps(result, allow_nan=False)


def test_all_missing_and_empty_are_unknown_not_zero():
    for records in ([], [{"cost_usd": pd.NA, "latency_ms": np.nan, "correct": None}]):
        result = summary(records)
        for field in ("accuracy", "total_cost_usd", "known_cost_usd", "latency_ms_p50",
                      "latency_ms_p95", "cache_hit_rate"):
            assert result[field] is None
        json.dumps(result, allow_nan=False)


def test_overflowed_subtotal_is_rejected_not_serialized():
    with np.errstate(over="ignore"):
        with pytest.raises(ValueError, match="subtotal"):
            summary([{"cost_usd": 1e308}, {"cost_usd": 1e308}])
