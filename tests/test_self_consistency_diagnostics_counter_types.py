"""AP544: synthetic metadata contract tests; no APIs or correctness claims."""
from collections import UserDict
from copy import deepcopy

import numpy as np
import pytest

from eval.self_consistency_diagnostics import (
    analyze_self_consistency_trace,
    self_consistency_tier_table,
)
from src.routers.cascade import run_self_consistency_cascade


class AmbiguousEquality:
    def __eq__(self, other):
        raise AssertionError("unvalidated metadata must not be compared")

    def __ne__(self, other):
        raise AssertionError("unvalidated metadata must not be compared")


class AmbiguousString(str):
    def __eq__(self, other):
        raise AssertionError("string subclasses must not bypass the contract")

    __ne__ = __eq__


class AmbiguousList(list):
    def __eq__(self, other):
        raise AssertionError("container equality must not be used")

    __ne__ = __eq__


def production_result(responses=("42", "42", "7"), *, k=3, min_votes=2):
    outputs = iter(responses)
    return run_self_consistency_cascade(
        lambda **kw: (next(outputs), {"latency_s": .5, "cost_usd": .01}),
        "synthetic only", k=k, min_votes=min_votes,
    )


ENTRY_POINTS = (analyze_self_consistency_trace, self_consistency_tier_table)


@pytest.mark.parametrize("analyze", ENTRY_POINTS)
@pytest.mark.parametrize("bad", [None, [], (), "result", 3, np.array([1, 2]), AmbiguousEquality()])
def test_result_requires_mapping_before_trace_access(analyze, bad):
    with pytest.raises(ValueError, match="^result must be a Mapping$"):
        analyze(bad)


@pytest.mark.parametrize("analyze", ENTRY_POINTS)
@pytest.mark.parametrize("bad", [True, False, np.bool_(True), np.bool_(False), 3.0,
                                 np.float64(3), "3", None, np.array([3, 3]),
                                 AmbiguousEquality(), 0, -1, np.int64(-3)])
def test_calls_count_rejects_bad_type_or_domain(analyze, bad):
    result = production_result()
    result["calls_count"] = bad
    with pytest.raises(ValueError, match="^calls_count must be a positive integer$"):
        analyze(result)


@pytest.mark.parametrize("analyze", ENTRY_POINTS)
@pytest.mark.parametrize("field,bad,message", [
    ("final_tier", None, "final_tier"),
    ("final_tier", True, "final_tier"),
    ("final_tier", np.array(["local", "local"]), "final_tier"),
    ("final_tier", AmbiguousEquality(), "final_tier"),
    ("final_tier", AmbiguousString("local"), "final_tier"),
    ("tiers_invoked", None, "tiers_invoked"),
    ("tiers_invoked", "local", "tiers_invoked"),
    ("tiers_invoked", ("local",) * 3, "tiers_invoked"),
    ("tiers_invoked", np.array(["local"] * 3), "tiers_invoked"),
    ("tiers_invoked", AmbiguousEquality(), "tiers_invoked"),
    ("tiers_invoked", ["local", np.array(["local", "local"]), "local"], "tiers_invoked"),
    ("tiers_invoked", ["local", AmbiguousEquality(), "local"], "tiers_invoked"),
    ("tiers_invoked", ["local", AmbiguousString("local"), "local"], "tiers_invoked"),
    ("tiers_invoked", ["local", True, "local"], "tiers_invoked"),
])
def test_path_metadata_validated_before_comparison(analyze, field, bad, message):
    result = production_result()
    result[field] = bad
    with pytest.raises(ValueError, match=message + " must be"):
        analyze(result)


@pytest.mark.parametrize("analyze", ENTRY_POINTS)
@pytest.mark.parametrize("field,bad", [
    ("calls_count", 4), ("calls_count", np.int64(6)),
    ("final_tier", "pro"), ("final_tier", "unknown"),
    ("tiers_invoked", []), ("tiers_invoked", ["local"] * 2),
    ("tiers_invoked", ["local", "flash", "local"]),
])
def test_well_typed_wrong_values_report_path_mismatch(analyze, field, bad):
    result = production_result()
    result[field] = bad
    with pytest.raises(ValueError, match="^result counters/path do not match trace$"):
        analyze(result)


@pytest.mark.parametrize("counter_type", [int, np.int32, np.int64, np.uint64])
@pytest.mark.parametrize("responses,tier,reason", [
    (["42", "42", "7"], "local", "consensus"),
    (["1", "2", "3", "42", "42", "7"], "flash", "consensus"),
    (list("abcdefghi"), "pro", "pro_fallback"),
])
def test_valid_mapping_integrals_and_producer_paths(counter_type, responses, tier, reason):
    result = production_result(responses)
    expected = analyze_self_consistency_trace(result)
    result["calls_count"] = counter_type(len(responses))
    result["tiers_invoked"] = AmbiguousList(result["tiers_invoked"])
    result = UserDict(result)
    diag = analyze_self_consistency_trace(result)
    assert diag == expected
    assert diag["final_tier"] == tier
    assert diag["acceptance_reason"] == reason
    assert diag["latency_s"] == .5 * len(responses)
    assert diag["rows"][-1]["cumulative_latency_s"] == .5 * len(responses)
    assert self_consistency_tier_table(result).to_dict("records") == diag["rows"]


@pytest.mark.parametrize("bad", [np.array(["local", "local"]), AmbiguousEquality()])
def test_trace_tier_cannot_trigger_ambiguous_comparison(bad):
    result = production_result()
    result["trace"][0]["tier"] = bad
    with pytest.raises(ValueError, match="trace must follow"):
        analyze_self_consistency_trace(result)


@pytest.mark.parametrize("bad", [True, np.bool_(True), 1.0, np.float64(1)])
def test_numeric_equal_single_call_counter_is_not_accepted(bad):
    result = production_result(["42"], k=1, min_votes=1)
    result["calls_count"] = bad
    with pytest.raises(ValueError, match="calls_count must be"):
        analyze_self_consistency_trace(result, k=1, min_votes=1)


def test_valid_result_not_mutated():
    result = production_result()
    before = deepcopy(result)
    for analyze in ENTRY_POINTS:
        analyze(result)
        assert result == before
