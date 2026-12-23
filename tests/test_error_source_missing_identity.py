"""Synthetic source identity regressions; no gold or dataset corrections."""
import copy

import numpy as np
import pandas as pd
import pytest

from eval.error_analysis import (
    analyze_non_monotonicity, plot_error_analysis_figures, routing_confusion_matrix,
    sample_error_cases_by_source, summarize_route_errors,
)


def _rows():
    sources = [None, pd.NA, np.nan, pd.NaT, "<missing>", "<missing>"]
    pairs = [(0, 1), (2, 0), (None, 1), (0, 3), (1, 1), (0, 2)]
    return [dict(id=str(i), source=s, predicted_tier=p, label=y,
                 correct_local=i % 2 == 0, correct_pro=False)
            for i, (s, (p, y)) in enumerate(zip(sources, pairs))]


def test_route_buckets_conserve_counts_rates_and_input():
    rows = _rows()
    before = copy.deepcopy(rows)
    result = summarize_route_errors(rows)
    table = result["by_source"].set_index("source_is_missing")
    assert len(table) == 2
    assert table.source.tolist() == ["<missing>", "<missing>"]
    assert table.n_total.tolist() == [4, 2]
    assert table.n_valid.tolist() == [3, 2]
    assert table.under_route.tolist() == [1, 1]
    assert table.over_route.tolist() == [1, 0]
    assert table.loc[True, "under_route_rate"] == pytest.approx(1 / 3)
    assert table.loc[False, "under_route_rate"] == pytest.approx(1 / 2)
    for col in ("n_total", "n_valid", "exact", "under_route", "over_route",
                "unsolvable_label3", "unknown_excluded"):
        assert table[col].sum() == result["overall"][col]
    pd.testing.assert_frame_equal(pd.DataFrame(rows), pd.DataFrame(before))
    assert rows[0]["source"] is None and rows[1]["source"] is pd.NA
    custom = [dict(row, origin=row["source"]) for row in rows]
    pd.testing.assert_frame_equal(summarize_route_errors(custom, source_col="origin")["by_source"],
                                  result["by_source"])


def test_non_monotonic_buckets_conserve_observations_and_ids():
    result = analyze_non_monotonicity(_rows())
    table = result["by_source"].set_index("source_is_missing")
    assert table.n_rows.tolist() == [4, 2]
    for pair in ("local_ok_pro_wrong", "local_ok_flash_wrong", "flash_ok_pro_wrong"):
        for key in (pair, pair + "_denominator"):
            assert table[key].sum() == result["overall"][key]
        assert sum(table[pair + "_ids"].tolist(), []) == result["overall"][pair + "_ids"]
    assert table.loc[True, "local_ok_pro_wrong_ids"] == ["0", "2"]
    assert table.loc[False, "local_ok_pro_wrong_ids"] == ["4"]


@pytest.mark.parametrize("fn", [summarize_route_errors, analyze_non_monotonicity])
def test_empty_tables_keep_explicit_identity_schema(fn):
    table = fn([])["by_source"]
    assert table.empty
    assert list(table.columns[:2]) == ["source", "source_is_missing"]


def test_sampler_keeps_its_existing_tagged_identity():
    result = sample_error_cases_by_source(_rows(), n_under=10, n_over=10)
    table = result["by_source"].query("route == 'under_route'")
    assert table.source_missing.tolist() == [True, False]
    assert table.available.tolist() == [1, 1]
    assert table.selected.tolist() == [1, 1]


def test_plot_disambiguates_missing_and_literal(tmp_path, monkeypatch):
    from matplotlib.axes import Axes
    captured = []
    original = Axes.set_xticks

    def capture(self, ticks, labels=None, **kwargs):
        if labels is not None:
            captured.append(list(labels))
        return original(self, ticks, labels, **kwargs)

    monkeypatch.setattr(Axes, "set_xticks", capture)
    rows = _rows()
    plot_error_analysis_figures(routing_confusion_matrix(rows)["matrix"],
                               summarize_route_errors(rows)["by_source"], tmp_path)
    assert ["<missing>", "'<missing>'"] in captured
