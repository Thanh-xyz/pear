"""Hand-counted integration and metamorphic checks; exclusively synthetic."""
import copy
import json

import pandas as pd
import pytest

from eval.error_analysis import MISSING_SOURCE, summarize_route_errors
from examples.route_label3_denominators_offline import (
    ROUTES, analyze_scope, run_example, synthetic_fixture,
)


def test_every_matrix_cell_and_source_counts_match_hand_table():
    rows = synthetic_fixture()
    before = copy.deepcopy(rows)
    result = analyze_scope(rows)
    confusion = result["confusion"]
    matrix = confusion["matrix"]
    assert matrix.index.tolist() == [0, 1, 2]
    assert matrix.columns.tolist() == [0, 1, 2, 3]
    assert matrix.shape == (3, 4)
    assert matrix.values.tolist() == [[1, 1, 2, 1], [1, 1, 1, 1], [1, 1, 1, 1]]
    assert int(matrix.values.sum()) == confusion["n_valid"] == 13
    assert confusion["n_total"] == 16 == 13 + confusion["n_excluded_unknown"]
    expected = {"A": (6, 5, 1, 3, 0, 1, 1),
                "B": (5, 4, 1, 1, 1, 1, 1),
                MISSING_SOURCE: (4, 4, 1, 0, 2, 1, 0),
                "unknown": (1, 0, 0, 0, 0, 0, 1)}
    summary = result["production_summary"]
    keys = ("n_total", "n_valid", *ROUTES, "unknown_excluded")
    assert tuple(summary["overall"][k] for k in keys) == (16, 13, 3, 4, 3, 3, 3)
    groups = summary["by_source"].set_index("source")
    for source, counts in expected.items():
        assert tuple(groups.loc[source, k] for k in keys) == counts
        for route in ROUTES:
            expected_rate = groups.loc[source, route] / counts[1] if counts[1] else None
            assert groups.loc[source, route + "_rate"] == expected_rate
    for key in keys:
        assert sum(groups[key]) == summary["overall"][key]
    for route in ROUTES:
        assert summary["overall"][route + "_rate"] == summary["overall"][route] / 13
    assert summary["overall"]["over_route_wasted_cost_usd"] is None
    assert summary["overall"] == summarize_route_errors(rows)["overall"]
    pd.testing.assert_frame_equal(summary["by_source"], summarize_route_errors(rows)["by_source"])
    assert rows == before


def test_unknown_changes_only_coverage_and_label3_changes_valid_denominator():
    scopes = run_example()["scopes"]
    base = scopes["solvable"]
    unknown = scopes["solvable_plus_unknown"]
    label3 = scopes["solvable_plus_label3"]
    for result, total, valid, excluded in [(base, 10, 10, 0), (unknown, 13, 10, 3),
                                           (label3, 13, 13, 0)]:
        c = result["confusion"]
        assert (c["n_total"], c["n_valid"], c["n_excluded_unknown"]) == (total, valid, excluded)
        view = result["example_denominators"][0]
        assert view["coverage"] == {"numerator": valid, "denominator": total, "rate": valid / total}
        for route, numerator in [("under_route", 4), ("over_route", 3)]:
            assert view["all_valid_pairs"][route] == {
                "numerator": numerator, "denominator": valid, "rate": numerator / valid}
            assert view["conditional_solvable_pairs"][route] == {
                "numerator": numerator, "denominator": 10, "rate": numerator / 10}
            assert result["production_summary"]["overall"][route] == numerator
    for route in ROUTES:
        assert base["production_summary"]["overall"][route + "_rate"] == unknown["production_summary"]["overall"][route + "_rate"]
    assert label3["production_summary"]["overall"]["unsolvable_label3"] == 3
    assert label3["production_summary"]["overall"]["unknown_excluded"] == 0


@pytest.mark.parametrize("scope,total,valid,label3", [
    ("empty", 0, 0, 0), ("only_unknown", 3, 0, 0), ("only_label3", 3, 3, 3),
])
def test_degenerate_scopes_use_null_not_zero_for_undefined_rates(scope, total, valid, label3):
    result = run_example()["scopes"][scope]
    c = result["confusion"]
    overall = result["production_summary"]["overall"]
    assert (c["n_total"], c["n_valid"], c["n_excluded_unknown"]) == (total, valid, total - valid)
    assert overall["unsolvable_label3"] == label3
    assert overall["under_route"] == overall["over_route"] == 0
    assert overall["unsolvable_label3_rate"] == (1 if valid else None)
    view = result["example_denominators"][0]
    for fraction in view["conditional_solvable_pairs"].values():
        assert fraction["denominator"] == 0 and fraction["rate"] is None
    if not valid:
        assert all(view["all_valid_pairs"][r]["rate"] is None for r in ROUTES)
    assert view["coverage"]["rate"] == (valid / total if total else None)
    # Strict JSON forbids NaN and preserves undefined as null.
    assert json.loads(json.dumps(result, allow_nan=False)) == result


def test_per_source_example_fractions_and_missing_bucket():
    result = analyze_scope(synthetic_fixture())
    counts = result["production_summary"]["by_source"].set_index("source")
    for view in result["example_denominators"][1:]:
        group = counts.loc[view["source"]]
        for route in ("exact", "under_route", "over_route"):
            f = view["conditional_solvable_pairs"][route]
            assert f["numerator"] == group[route]
            assert f["denominator"] == group["n_valid"] - group["unsolvable_label3"]
            assert f["rate"] == (f["numerator"] / f["denominator"] if f["denominator"] else None)
    assert set(counts.index) == {"A", "B", MISSING_SOURCE, "unknown"}


def test_permutations_preserve_matrix_counts_and_named_source_views():
    rows = synthetic_fixture()
    baseline = analyze_scope(rows)
    for reordered in (rows[::-1], rows[5:] + rows[:5]):
        actual = analyze_scope(reordered)
        pd.testing.assert_frame_equal(actual["confusion"]["matrix"], baseline["confusion"]["matrix"])
        assert actual["production_summary"]["overall"] == baseline["production_summary"]["overall"]
        pd.testing.assert_frame_equal(
            actual["production_summary"]["by_source"].set_index("source").sort_index(),
            baseline["production_summary"]["by_source"].set_index("source").sort_index())
        assert {v["source"]: v for v in actual["example_denominators"]} == {
            v["source"]: v for v in baseline["example_denominators"]}


def test_nonmonotonic_over_route_does_not_imply_chosen_correctness():
    row = next(r for r in synthetic_fixture() if r["id"] == "synthetic-2-0")
    assert (row["correct_local"], row["correct_flash"], row["correct_pro"]) == (True, False, False)
    result = analyze_scope([row])["production_summary"]["overall"]
    assert result["over_route"] == 1
    assert row["correct_pro"] is False  # chosen tier wrong despite solvable label 0
    assert result["over_route_wasted_cost_usd"] is None  # no invented prices


def test_full_example_serializes_as_synthetic_only():
    example = json.loads(json.dumps(run_example(), allow_nan=False))
    assert example["synthetic"] is True and example["real_test_evidence"] is False
    assert len(example["fixture"]) == 16
