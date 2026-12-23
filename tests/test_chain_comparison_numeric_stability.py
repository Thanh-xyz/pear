"""Synthetic paired telemetry regressions; no model calls or benchmark claims."""
import json
import math
import sys
from fractions import Fraction

import pytest

from eval.chain_comparison import compare_chain_logs


def row(identity, config, **telemetry):
    return dict(id=identity, config=config, split="val", final_text="synthetic",
                correct=True, **telemetry)


def compare(records):
    return compare_chain_logs(records, left_config="C0", right_config="C2-mix")


def exact_mean(values):
    # Independent exact-rational oracle, not a floating-point sum/divide.
    return float(sum(map(Fraction, values), Fraction()) / len(values))


CASES = [
    pytest.param([0.0] * 3, [1e308] * 3, id="positive-deltas"),
    pytest.param([1e308] * 3, [0.0] * 3, id="negative-deltas"),
    pytest.param([1e308, 1.6e308, 1.4e308], [1.6e308, 1.7e308, 1.5e308],
                 id="both-large"),
    pytest.param([0.0, 0.0, 1e308, 1e308], [1e308, 1e308, 0.0, 0.0],
                 id="opposite-deltas-cancel"),
    pytest.param([0.0, 0.0, 1e308, 1e308, 0.0], [1e308, 1e308, 0.0, 0.0, 5.0],
                 id="cancellation-preserves-residual"),
    pytest.param([0.0] * 3, [0.0] * 3, id="all-zero"),
    pytest.param([1e308], [1.5e308], id="single-pair"),
    pytest.param([sys.float_info.max] * 2, [sys.float_info.max] * 2,
                 id="largest-finite"),
    pytest.param([5e-324] * 2, [1e-323] * 2, id="subnormal-not-divided-away"),
    pytest.param([1, 4, 8], [3, 1, 12], id="ordinary-fixture"),
]


@pytest.mark.parametrize("field", ["cost_usd", "latency_s"])
@pytest.mark.parametrize("left,right", CASES)
def test_paired_means_are_finite_and_accurate(field, left, right):
    expected = dict(left_mean=exact_mean(left), right_mean=exact_mean(right),
                    mean_delta=exact_mean([y - x for x, y in zip(left, right)]))
    original = None
    for values in (list(zip(left, right)), list(reversed(list(zip(left, right))))):
        # Reassign sorted identities too: actually reverse the aggregation order.
        records = []
        for index, (x, y) in enumerate(values):
            records += [row(str(index), "C0", **{field: x}),
                        row(str(index), "C2-mix", **{field: y})]
        result = compare(records)
        assert result == compare(list(reversed(records)))
        measured = result["telemetry"][field]
        assert set(measured) == {"n_pair_measured", "n_missing", "coverage",
                                 "left_mean", "right_mean", "mean_delta"}
        assert measured["n_pair_measured"] == len(left)
        assert measured["n_missing"] == 0
        assert measured["coverage"] == 1.0
        for key, value in expected.items():
            assert math.isfinite(measured[key])
            assert measured[key] == pytest.approx(value, rel=2e-15, abs=0.0)
        for pair, (x, y) in zip(result["pairs"], values):
            assert pair[f"delta_{field}"] == y - x
        if original is not None:
            assert measured == original
        original = measured
        json.dumps(result, allow_nan=False)


def test_missing_telemetry_keeps_paired_denominators_and_unknown_outcomes():
    records = []
    for index in range(3):
        records += [row(str(index), "C0", cost_usd=1e308),
                    row(str(index), "C2-mix", cost_usd=1.5e308)]
    records[0]["correct"] = None
    records[2].update(correct=None, error="synthetic failure", final_text=None)
    records += [row("missing-right", "C0", cost_usd=1e308, latency_s=2),
                row("missing-right", "C2-mix", cost_usd=None, latency_s=4),
                row("missing-left", "C0"),
                row("missing-left", "C2-mix", cost_usd=1e308),
                row("unpaired", "C0", cost_usd=1e308, latency_s=1e308)]
    result = compare(records)
    assert (result["n_matched"], result["n_error"], result["n_unknown"],
            result["n_pair_graded"], result["n_left_only"]) == (5, 1, 1, 3, 1)
    cost = result["telemetry"]["cost_usd"]
    assert cost == dict(n_pair_measured=3, n_missing=2, coverage=3 / 5,
                        left_mean=1e308, right_mean=1.5e308,
                        mean_delta=1.5e308 - 1e308)
    assert result["telemetry"]["latency_s"] == dict(
        n_pair_measured=1, n_missing=4, coverage=1 / 5,
        left_mean=2, right_mean=4, mean_delta=2)
    for pair in result["pairs"][-2:]:
        assert pair["delta_cost_usd"] is None
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("records", [[], [row("a", "C0")],
    [row("a", "C0", cost_usd=1e308), row("a", "C2-mix", cost_usd=None)]])
def test_no_paired_measurements_stay_unknown(records):
    result = compare(records)
    for telemetry in result["telemetry"].values():
        assert telemetry["n_pair_measured"] == 0
        assert telemetry["n_missing"] == result["n_matched"]
        assert telemetry["coverage"] == (0 if result["n_matched"] else None)
        assert telemetry["left_mean"] is None
        assert telemetry["right_mean"] is None
        assert telemetry["mean_delta"] is None


@pytest.mark.parametrize("field", ["cost_usd", "latency_s"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), -1.0])
@pytest.mark.parametrize("config", ["C0", "C2-mix", "C1"])
def test_invalid_telemetry_is_rejected_even_before_selection(field, value, config):
    records = [row("a", "C0"), row("a", "C2-mix"),
               row("invalid", config, **{field: value})]
    with pytest.raises(ValueError, match=field):
        compare(records)
