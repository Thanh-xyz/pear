"""Offline checks for routing errors, review samples and static figures."""
import matplotlib
import numpy as np
import pandas as pd
import pytest
from PIL import Image

from eval.error_analysis import (
    LABELS,
    MISSING_SOURCE,
    TIERS,
    analyze_non_monotonicity,
    classify_route_error,
    plot_error_analysis_figures,
    routing_confusion_matrix,
    sample_error_cases,
    summarize_route_errors,
)


def test_confusion_matrix_excludes_unknown_pairs_and_preserves_axes():
    rows = [
        {"tier": np.int64(0), "truth": 2.0},
        {"tier": 0, "truth": 2},
        {"tier": 1, "truth": 3},
        {"tier": 2, "truth": 0},
        {"tier": 1, "truth": None},
        {"tier": None, "truth": 3},
        {"tier": np.nan, "truth": 1},
        {"tier": 0, "truth": np.nan},
        {"tier": 2, "truth": pd.NA},
        {"tier": 3, "truth": 3},
        {"tier": 1, "truth": -1},
        {"tier": 1.5, "truth": 0},
        {"tier": True, "truth": 1},
        {"tier": 0, "truth": "2"},
        {},
    ]
    columns = {"pred_col": "tier", "label_col": "truth"}
    result = routing_confusion_matrix(rows, **columns)
    matrix = result["matrix"]
    assert (result["n_total"], result["n_valid"], result["n_excluded_unknown"]) == (15, 4, 11)
    assert matrix.shape == (3, 4)
    assert tuple(matrix.index) == TIERS == (0, 1, 2)
    assert tuple(matrix.columns) == LABELS == (0, 1, 2, 3)
    assert (matrix.index.name, matrix.columns.name) == ("predicted_tier", "true_label")
    assert matrix.to_numpy().tolist() == [[0, 0, 2, 0], [0, 0, 0, 1], [1, 0, 0, 0]]
    counts = summarize_route_errors(rows, **columns)["overall"]
    assert counts["unknown_excluded"] == 11
    assert counts["unsolvable_label3"] == 1


def test_classification_for_every_valid_pair():
    assert [[classify_route_error(tier, label) for label in LABELS] for tier in TIERS] == [
        ["exact", "under_route", "under_route", "unsolvable_label3"],
        ["over_route", "exact", "under_route", "unsolvable_label3"],
        ["over_route", "over_route", "exact", "unsolvable_label3"],
    ]


def test_summary_rates_and_partially_known_costs_by_source():
    rows = [
        {"origin": "A", "predicted_tier": 2, "label": 1, "cost_pro": 0.7, "cost_flash": 0.2},
        {"origin": "A", "predicted_tier": 1, "label": 0, "cost_flash": 0.1, "cost_local": 0},
        {"origin": "A", "predicted_tier": 0, "label": 1},
        {"origin": "A", "predicted_tier": 1, "label": 1},
        {"origin": "A", "predicted_tier": 2, "label": 3},
        {"origin": "B", "predicted_tier": 2, "label": 0, "cost_local": 0, "cost_pro": None},
        {"origin": "B", "predicted_tier": 0, "label": None},
        {"origin": "C", "predicted_tier": None, "label": 2},
    ]
    summary = summarize_route_errors(rows, source_col="origin")
    overall = summary["overall"]
    assert overall["n_total"] == 8 and overall["n_valid"] == 6
    for route, count in {"exact": 1, "under_route": 1, "over_route": 3, "unsolvable_label3": 1}.items():
        assert overall[route] == count
        assert overall[f"{route}_rate"] == pytest.approx(count / 6)
    assert overall["unknown_excluded"] == 2
    assert overall["unknown_excluded_rate"] == 2 / 8
    assert overall["known_wasted_cost_usd"] == pytest.approx(0.6)
    assert overall["unknown_wasted_cost_count"] == 1
    assert overall["over_route_wasted_cost_usd"] is None

    sources = summary["by_source"].set_index("source")
    assert sources.loc["A", "over_route_rate"] == 2 / 5
    assert sources.loc["A", "under_route_rate"] == 1 / 5
    assert sources.loc["A", "over_route_wasted_cost_usd"] == pytest.approx(0.6)
    assert sources.loc["A", "unknown_wasted_cost_count"] == 0
    assert sources.loc["B", "over_route_rate"] == 1
    assert sources.loc["B", "over_route_wasted_cost_usd"] is None
    assert sources.loc["B", "known_wasted_cost_usd"] is None
    assert sources.loc["C", "under_route_rate"] is None
    assert sources.loc["C", "unknown_excluded_rate"] == 1


@pytest.mark.parametrize("costs", [
    {}, {"cost_pro": 0.5}, {"cost_pro": 0.5, "cost_local": None},
    {"cost_pro": np.nan, "cost_local": 0}, {"cost_pro": 0.5, "cost_local": pd.NA},
    {"cost_pro": True, "cost_local": 0}, {"cost_pro": np.inf, "cost_local": 0},
])
def test_unobserved_costs_never_become_zero(costs):
    row = {"predicted_tier": 2, "label": 0, **costs}
    overall = summarize_route_errors([row])["overall"]
    assert overall["over_route_wasted_cost_usd"] is None
    assert overall["known_wasted_cost_usd"] is None
    assert overall["unknown_wasted_cost_count"] == 1


def test_known_zero_cost_is_distinct_from_missing():
    row = {"predicted_tier": 2, "label": 0, "cost_pro": 0.2, "cost_local": 0.2}
    overall = summarize_route_errors([row])["overall"]
    assert overall["over_route_wasted_cost_usd"] == 0
    assert overall["known_wasted_cost_usd"] == 0
    assert overall["unknown_wasted_cost_count"] == 0


def test_seeded_sampling_keeps_verbatim_fields_and_does_not_mark_input():
    rows = [
        {"id": f"{index:04d}", "gold": "001.00", "question": r" Tính $\frac{1}{2}$? ",
         "prediction": index % 2, "truth": 1 - index % 2, "review_status": "reviewed"}
        for index in range(80)
    ]
    columns = {"pred_col": "prediction", "label_col": "truth"}
    samples = sample_error_cases(rows, **columns)
    assert samples == sample_error_cases(rows, seed=42, **columns)
    assert samples != sample_error_cases(rows, seed=43, **columns)
    for route, size in (("under_route", 30), ("over_route", 20)):
        cases = samples[route]
        assert len(cases) == len({row["id"] for row in cases}) == size
        for case in cases:
            original = rows[int(case["id"])]
            assert original["review_status"] == "reviewed"
            assert case == {**original, "review_status": "not_reviewed"}
            assert classify_route_error(case["prediction"], case["truth"]) == route


def test_sampling_caps_at_available_cases_and_skips_unknowns_and_label3():
    rows = [{"id": str(index), "predicted_tier": 1, "label": label}
            for index, label in enumerate((0, 1, 2, 3, None, pd.NA))]
    samples = sample_error_cases(rows)
    assert [row["id"] for row in samples["under_route"]] == ["2"]
    assert [row["id"] for row in samples["over_route"]] == ["0"]
    assert sample_error_cases(rows, n_under=0, n_over=0) == {"under_route": [], "over_route": []}
    with pytest.raises(ValueError, match="nonnegative"):
        sample_error_cases(rows, n_under=-1)


def test_non_monotonicity_observes_each_pair_separately():
    rows = [
        {"id": "01", "source": "A", "correct_local": True, "correct_flash": False, "correct_pro": False},
        {"id": "02", "source": "A", "correct_local": None, "correct_flash": True, "correct_pro": False},
        {"id": "03", "source": "A", "correct_local": True, "correct_flash": True, "correct_pro": pd.NA},
        {"id": "04", "source": "A", "correct_local": False, "correct_flash": True, "correct_pro": True},
        {"id": "05", "source": "B", "correct_local": np.bool_(True), "correct_pro": np.bool_(False)},
        {"id": "06", "source": "B", "correct_local": 1, "correct_flash": "False", "correct_pro": np.nan},
        {"id": "07", "source": "B", "correct_local": False, "correct_pro": True},
        {"id": "08", "source": "B", "correct_local": False, "correct_flash": False},
        {"id": "09", "source": "B", "correct_local": True, "correct_flash": True},
    ]
    result = analyze_non_monotonicity(rows)
    overall = result["overall"]
    assert result["n_rows"] == 9
    for pair, denominator, ids in [
        ("local_ok_pro_wrong", 4, ["01", "05"]),
        ("local_ok_flash_wrong", 5, ["01"]),
        ("flash_ok_pro_wrong", 3, ["02"]),
    ]:
        assert overall[pair] == len(ids)
        assert overall[f"{pair}_denominator"] == denominator
        assert overall[f"{pair}_rate"] == pytest.approx(len(ids) / denominator)
        assert overall[f"{pair}_ids"] == ids
    sources = result["by_source"].set_index("source")
    assert sources.loc["A", "local_ok_pro_wrong_rate"] == 1 / 2
    assert sources.loc["B", "local_ok_pro_wrong_ids"] == ["05"]
    assert sources.loc["B", "flash_ok_pro_wrong_denominator"] == 0
    assert sources.loc["B", "flash_ok_pro_wrong_rate"] is None


def test_empty_observations_preserve_schema_and_unknown_rates():
    matrix = routing_confusion_matrix([])["matrix"]
    assert matrix.shape == (3, 4) and matrix.to_numpy().sum() == 0
    summary = summarize_route_errors([])
    assert summary["by_source"].empty
    assert summary["overall"]["unknown_excluded_rate"] is None
    assert summary["overall"]["exact_rate"] is None
    assert sample_error_cases([]) == {"under_route": [], "over_route": []}
    assert analyze_non_monotonicity([])["overall"]["local_ok_pro_wrong_rate"] is None


@pytest.mark.parametrize("rows", [[], [
    {"source": "A", "predicted_tier": 1, "label": 2},
    {"source": "B", "predicted_tier": 2, "label": 1},
    {"source": "C", "predicted_tier": 1, "label": None},
]])
def test_figures_are_readable_pngs_and_close_only_their_own_figures(tmp_path, rows):
    import matplotlib.pyplot as plt

    assert matplotlib.get_backend().lower() == "agg"
    output = tmp_path / "figures"
    caller_figure = plt.figure()
    try:
        before = plt.get_fignums()
        paths = plot_error_analysis_figures(
            routing_confusion_matrix(rows)["matrix"], summarize_route_errors(rows)["by_source"], output
        )
        assert plt.get_fignums() == before
    finally:
        plt.close(caller_figure)
    assert paths == {name: output / f"{name}.png" for name in ("confusion_matrix", "error_rates_by_source")}
    for path in paths.values():
        assert path.stat().st_size > 0
        with Image.open(path) as image:
            assert image.format == "PNG"
            image.load()
            assert image.width > 0 and image.height > 0


def test_plot_closes_figure_on_save_error(tmp_path, monkeypatch):
    import matplotlib.pyplot as plt

    def fail_save(*args, **kwargs):
        raise OSError("save failed")

    monkeypatch.setattr(plt.Figure, "savefig", fail_save)
    before = plt.get_fignums()
    with pytest.raises(OSError, match="save failed"):
        plot_error_analysis_figures(
            routing_confusion_matrix([])["matrix"], summarize_route_errors([])["by_source"], tmp_path
        )
    assert plt.get_fignums() == before


def test_wasted_cost_clamps_negative_deltas_and_exposes_signed_net_delta():
    """Regression test for EA-F01: negative deltas never cancel positive waste."""
    rows = [
        {"predicted_tier": 2, "label": 1, "cost_pro": 0.01, "cost_flash": 0.03},
        {"predicted_tier": 2, "label": 1, "cost_pro": 0.05, "cost_flash": 0.03},
    ]
    overall = summarize_route_errors(rows)["overall"]
    assert overall["over_route_wasted_cost_usd"] == pytest.approx(0.02)
    assert overall["known_wasted_cost_usd"] == pytest.approx(0.02)
    assert overall["over_route_net_cost_delta_usd"] == pytest.approx(0.0)
    assert overall["known_net_cost_delta_usd"] == pytest.approx(0.0)
    assert overall["unknown_wasted_cost_count"] == 0


def test_missing_source_and_literal_unknown_stay_distinct():
    """Regression test for EA-F02: source=None does not merge with source='unknown'."""
    rows = [
        {"id": "1", "source": None, "predicted_tier": 0, "label": 1, "correct_local": True, "correct_pro": False},
        {"id": "2", "source": "unknown", "predicted_tier": 1, "label": 1, "correct_local": False, "correct_pro": True},
    ]
    summary = summarize_route_errors(rows)["by_source"].set_index("source")
    assert set(summary.index) == {MISSING_SOURCE, "unknown"}
    assert summary.loc[MISSING_SOURCE, "under_route_rate"] == pytest.approx(1.0)
    assert summary.loc["unknown", "under_route_rate"] == pytest.approx(0.0)

    nm = analyze_non_monotonicity(rows)["by_source"].set_index("source")
    assert set(nm.index) == {MISSING_SOURCE, "unknown"}
    assert nm.loc[MISSING_SOURCE, "local_ok_pro_wrong_rate"] == pytest.approx(1.0)
    assert nm.loc["unknown", "local_ok_pro_wrong_rate"] == pytest.approx(0.0)


def test_extreme_cost_values_do_not_raise_overflow():
    """Regression test for EA-F03: 10**400 and fsum overflow return None instead of crashing."""
    huge_int_row = {"predicted_tier": 2, "label": 0, "cost_pro": 10**400, "cost_local": 0}
    res_huge = summarize_route_errors([huge_int_row])["overall"]
    assert res_huge["over_route_wasted_cost_usd"] is None
    assert res_huge["known_wasted_cost_usd"] is None
    assert res_huge["unknown_wasted_cost_count"] == 1

    overflow_rows = [
        {"predicted_tier": 2, "label": 0, "cost_pro": 1e308, "cost_local": 0.0},
        {"predicted_tier": 2, "label": 0, "cost_pro": 1e308, "cost_local": 0.0},
    ]
    res_overflow = summarize_route_errors(overflow_rows)["overall"]
    assert res_overflow["over_route_wasted_cost_usd"] is None
    assert res_overflow["known_wasted_cost_usd"] is None
    assert res_overflow["over_route_net_cost_delta_usd"] is None


def test_plot_handles_bare_empty_by_source_and_validates_schema_before_writing(tmp_path):
    """Regression test for EA-F04: bare empty DataFrame renders cleanly; invalid schema fails atomically."""
    matrix = routing_confusion_matrix([])["matrix"]
    out_empty = tmp_path / "empty_ok"
    paths = plot_error_analysis_figures(matrix, pd.DataFrame(), out_empty)
    assert paths["confusion_matrix"].exists()
    assert paths["error_rates_by_source"].exists()

    out_bad = tmp_path / "bad_schema"
    with pytest.raises(ValueError, match="missing required columns"):
        plot_error_analysis_figures(matrix, pd.DataFrame({"source": ["A"]}), out_bad)
    assert not out_bad.exists()
