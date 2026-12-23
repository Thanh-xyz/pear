from copy import deepcopy
from fractions import Fraction
import math

import pandas as pd
import pytest

from eval.chain_eval import RUBRIC_CRITERIA
from examples.tutor_mode_confounded_agreement_offline import (
    build_fixture, paired_frame, run_example, summarize_pairs,
)


def independent_pearson(x, y):
    n = len(x)
    cov = n * sum(a*b for a, b in zip(x, y)) - sum(x)*sum(y)
    varx = n*sum(a*a for a in x) - sum(x)**2
    vary = n*sum(b*b for b in y) - sum(y)**2
    return cov / math.sqrt(varx*vary)


def test_locked_witness_and_independent_correlations():
    result = run_example()
    assert result["fixture_sha256"] == run_example()["fixture_sha256"]
    expected = {"hint": ([1,1,2,2], [2,2,1,1]),
                "full": ([4,4,5,5], [5,5,4,4]),
                "pooled": ([1,1,2,2,4,4,5,5], [2,2,1,1,5,5,4,4])}
    for mode, (x, y) in expected.items():
        rows = result["summary"].query("mode == @mode")
        assert len(rows) == len(RUBRIC_CRITERIA) + 1
        for r in rows.to_dict("records"):
            assert r["pearson"] == pytest.approx(independent_pearson(x, y))
            # Average tied ranks computed independently with pandas.
            rx, ry = pd.Series(x).rank().tolist(), pd.Series(y).rank().tolist()
            assert r["spearman"] == pytest.approx(independent_pearson(rx, ry))
            assert r["n_identity_pairs"] == len(x)
            assert r["n_pairs"] == len(x) * (4 if r["criterion"] == "overall_cells" else 1)
            assert r["exact_agreement"] == 0
            assert r["mae"] == 1
            assert r["within_one_agreement"] == 1
    overall = result["summary"].query("criterion == 'overall_cells'").set_index("mode")
    assert overall.loc["pooled", "pearson"] == pytest.approx(float(Fraction(4, 5)))
    assert overall.loc["pooled", "spearman"] == pytest.approx(.6)
    assert overall.loc["pooled", "pearson"] > overall.loc[["hint", "full"], "pearson"].max()


def test_fixture_provenance_and_permutation():
    packet, left, right = build_fixture()
    before = deepcopy((packet, left, right))
    assert all(i["review_status"] == "not_reviewed" for i in packet["items"])
    assert all(r["reviewer_kind"] == "fixture" for r in left + right)
    assert {r["id"] for r in left if r["mode"] == "hint"} == {r["id"] for r in left if r["mode"] == "full"}
    pd.testing.assert_frame_equal(paired_frame(packet, left, right),
                                  paired_frame(packet, left[::-1], right[2:] + right[:2]))
    assert run_example()["permutation_invariant"]
    assert (packet, left, right) == before


@pytest.mark.parametrize("fault", ["missing", "duplicate", "hash", "mode", "out_of_range"])
def test_identity_and_validation_fail_closed(fault):
    packet, left, right = build_fixture()
    if fault == "missing": right.pop()
    if fault == "duplicate": right.append(deepcopy(right[0]))
    if fault == "hash": right[0]["payload_hash"] = "bad"
    if fault == "mode": right[0]["mode"] = "full"
    if fault == "out_of_range": right[0]["scores"][RUBRIC_CRITERIA[0]] = 6
    with pytest.raises(ValueError):
        paired_frame(packet, left, right)


def test_small_constant_empty_strata_reasons():
    frame = run_example()["paired"].query("mode == 'hint'")
    for size, reason in [(0, "fewer_than_two_pairs"), (1, "fewer_than_two_pairs"),
                         (2, "constant_reference_or_judge")]:
        table = summarize_pairs(frame.iloc[:size])
        row = table.query("mode == 'pooled' and criterion != 'overall_cells'").iloc[0]
        assert row["pearson"] is None or pd.isna(row["pearson"])
        assert row["correlation_undefined_reason"] == reason
