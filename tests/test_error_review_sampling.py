"""Synthetic-only checks for opt-in balanced source sampling."""
import copy

import numpy as np
import pandas as pd
import pytest

from eval.error_analysis import sample_error_cases, sample_error_cases_by_source


def fixture_rows():
    rows = []
    for source, count in (("large", 45), ("small", 1), (None, 4), ("<missing>", 8)):
        for pred, label in ((0, 2), (2, 0)):
            for i in range(count):
                rows.append({"id": str(len(rows)), "source": source,
                             "predicted_tier": pred, "label": label,
                             "question": r" $\frac{1}{2}$ ", "review_status": "reviewed"})
    return rows


def test_balanced_30_20_redistribution_reproducibility_and_no_mutation():
    rows = fixture_rows()
    before = copy.deepcopy(rows)
    result = sample_error_cases_by_source(rows)
    again = sample_error_cases_by_source(rows)
    assert result["samples"] == again["samples"]
    pd.testing.assert_frame_equal(result["by_source"], again["by_source"])
    assert result["samples"] != sample_error_cases_by_source(rows, seed=43)["samples"]
    assert rows == before
    table = result["by_source"]
    for route, target, expected in (("under_route", 30, [17, 1, 4, 8]),
                                     ("over_route", 20, [8, 1, 4, 7])):
        # Verify capped round-robin explicitly, independently of pool draws.
        counts = table.loc[table.route.eq(route)]
        assert counts.selected.tolist() == expected
        assert counts.target.sum() == target
        assert counts.selected.gt(0).all()
        cases = result["samples"][route]
        assert len(cases) == len({r["id"] for r in cases}) == target
        assert all(r["review_status"] == "not_reviewed" for r in cases)
    assert table.source_missing.sum() == 2  # not merged with literal '<missing>'


@pytest.mark.parametrize("target", [0, 1, 3, 4, 200])
def test_budget_and_coverage(target):
    result = sample_error_cases_by_source(fixture_rows(), n_under=target, n_over=target)
    for route in ("under_route", "over_route"):
        assert len(result["samples"][route]) == min(target, 58)
        counts = result["by_source"].loc[lambda t: t.route.eq(route)]
        if target >= 4:
            assert counts.selected.gt(0).all()
    assert result["overall"].shortfall.tolist() == [max(0, target - 58)] * 2


def test_empty_single_source_and_custom_columns():
    empty = sample_error_cases_by_source([])
    assert empty["by_source"].empty
    assert empty["samples"] == {"under_route": [], "over_route": []}
    assert empty["overall"].shortfall.tolist() == [30, 20]
    row = {"id": "x", "origin": "A", "p": 0, "y": 1}
    result = sample_error_cases_by_source([row], pred_col="p", label_col="y", source_col="origin")
    assert result["samples"]["under_route"] == [dict(row, review_status="not_reviewed")]
    assert result["overall"].shortfall.tolist() == [29, 20]


@pytest.mark.parametrize("pred,label", [(True, 1), (0, True), (None, 2), (pd.NA, 1),
                                         ("0", 1), (0, "2"), (1.5, 2), (3, 0),
                                         (0, 3), (1, 1), (0, float("nan"))])
def test_invalid_exact_and_label3_excluded(pred, label):
    row = {"id": "bad", "predicted_tier": pred, "label": label}
    result = sample_error_cases_by_source([row])
    assert result["samples"] == {"under_route": [], "over_route": []}
    assert result["by_source"].available.sum() == 0


@pytest.mark.parametrize("kwargs", [{"n_under": -1}, {"n_over": True}, {"n_under": 1.5},
                                     {"seed": -1}, {"seed": True}, {"seed": 1.5},
                                     {"source_col": ""}, {"pred_col": None}])
def test_invalid_arguments(kwargs):
    with pytest.raises(ValueError):
        sample_error_cases_by_source([], **kwargs)


@pytest.mark.parametrize("rows", [[{}], [{"id": ""}], [{"id": 1}],
                                   [{"id": "x"}, {"id": "x"}],
                                   [{"id": "x", "source": []}]])
def test_invalid_identity_or_source(rows):
    with pytest.raises(ValueError):
        sample_error_cases_by_source(rows)


def test_missing_variants_and_ineligible_source_accounting():
    rows = [{"id": str(i), "source": s, "predicted_tier": 0, "label": 1}
            for i, s in enumerate([None, np.nan, pd.NA])]
    rows.append({"id": "excluded", "source": "empty", "label": 3, "predicted_tier": 0})
    result = sample_error_cases_by_source(rows, n_under=4)
    table = result["by_source"].loc[lambda t: t.route.eq("under_route")]
    assert table.target.tolist() == [2, 2]
    assert table.available.tolist() == [3, 0]
    assert table.selected.tolist() == [3, 0]


def test_legacy_default_matches_original_rng_algorithm():
    rows = fixture_rows()
    rng = np.random.default_rng(42)
    expected = {}
    for route, pred, size in (("under_route", 0, 30), ("over_route", 2, 20)):
        pool = [r for r in rows if r["predicted_tier"] == pred]
        expected[route] = [dict(pool[i], review_status="not_reviewed")
                           for i in rng.choice(len(pool), size=size, replace=False)]
    assert sample_error_cases(rows) == expected
