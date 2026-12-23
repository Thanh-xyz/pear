"""AP557: final-answer contract, synthetic generators only; not correctness."""
from copy import deepcopy
from unittest.mock import Mock

import numpy as np
import pytest

import eval.self_consistency_diagnostics as diagnostics
from src.routers.cascade import run_self_consistency_cascade


ENTRY_POINTS = (diagnostics.analyze_self_consistency_trace,
                diagnostics.self_consistency_tier_table)


def produce(responses=("42", "42", "7")):
    outputs = iter(responses)
    return run_self_consistency_cascade(
        lambda **kw: (next(outputs), {"latency_s": .5, "cost_usd": .125}),
        "synthetic only", k=3, min_votes=2,
    )


class HostileAnswer:
    def __init__(self, *, pretend_match=False):
        self.calls = []
        self.pretend_match = pretend_match

    def __eq__(self, other):
        self.calls.append("eq")
        if self.pretend_match:
            return True
        raise AssertionError("answer equality must not run")

    def __ne__(self, other):
        self.calls.append("ne")
        if self.pretend_match:
            return False
        raise AssertionError("answer inequality must not run")

    def __bool__(self):
        self.calls.append("bool")
        raise AssertionError("answer truthiness must not run")


class HostileString(str):
    __eq__ = HostileAnswer.__eq__
    __ne__ = HostileAnswer.__ne__
    __bool__ = HostileAnswer.__bool__

    def __new__(cls):
        obj = super().__new__(cls, "42")
        obj.calls = []
        obj.pretend_match = False
        return obj


@pytest.mark.parametrize("analyze", ENTRY_POINTS)
@pytest.mark.parametrize("bad", [
    np.array("42"), np.array(["42"]), np.array(["42", "42"]),
    [], ["42"], {}, {"answer": "42"}, True, False, np.bool_(True),
    42, 42.0, complex(42), np.int64(42), np.str_("42"),
])
def test_non_python_string_answer_rejected(analyze, bad):
    result = produce()
    result["answer"] = bad
    with pytest.raises(ValueError, match="answer.*Python.*str.*None"):
        analyze(result)


@pytest.mark.parametrize("analyze", ENTRY_POINTS)
@pytest.mark.parametrize("factory", [HostileAnswer,
                                     lambda: HostileAnswer(pretend_match=True),
                                     HostileString])
def test_custom_equality_and_truthiness_never_invoked(analyze, factory):
    result = produce()
    bad = factory()
    result["answer"] = bad
    with pytest.raises(ValueError, match="answer"):
        analyze(result)
    assert bad.calls == []


@pytest.mark.parametrize("analyze", ENTRY_POINTS)
def test_answer_type_checked_before_votes_and_telemetry(analyze, monkeypatch):
    result = produce()
    result["answer"] = np.array(["42", "42"])
    spies = []
    for name in ("_answer", "majority_consensus", "_telemetry"):
        spy = Mock(side_effect=AssertionError("must validate answer first"))
        monkeypatch.setattr(diagnostics, name, spy)
        spies.append(spy)
    with pytest.raises(ValueError, match="answer.*Python.*str.*None"):
        analyze(result)
    for spy in spies:
        spy.assert_not_called()


@pytest.mark.parametrize("responses,answer,tier,reason", [
    (["42", "42", "7"], "42", "local", "consensus"),
    (list("abc") + ["42", "42", "7"], "42", "flash", "consensus"),
    (list("abcdef") + ["42", "42", "7"], "42", "pro", "consensus"),
    (list("abcdefghi"), "i", "pro", "pro_fallback"),
    ([None, "", " "] * 3, None, "pro", "pro_fallback"),
])
def test_real_generator_output_parity(responses, answer, tier, reason):
    result = produce(responses)
    before = deepcopy(result)
    out = diagnostics.analyze_self_consistency_trace(result)
    assert out["answer"] == result["answer"] == answer
    assert out["final_tier"] == tier
    assert out["acceptance_reason"] == reason
    assert out["calls_count"] == len(responses)
    assert out["latency_s"] == result["latency_s"] == .5 * len(responses)
    assert out["cost_usd"] == result["cost_usd"] == .125 * len(responses)
    for index, row in enumerate(out["rows"], 1):
        assert row["cumulative_latency_s"] == 1.5 * index
    assert diagnostics.self_consistency_tier_table(result).to_dict("records") == out["rows"]
    assert result == before


@pytest.mark.parametrize("answer", [None, "", "wrong", " 42 "])
def test_well_typed_mismatch_still_rejected_without_normalization(answer):
    result = produce()
    result["answer"] = answer
    with pytest.raises(ValueError, match="final answer does not match consensus/fallback"):
        diagnostics.analyze_self_consistency_trace(result)
