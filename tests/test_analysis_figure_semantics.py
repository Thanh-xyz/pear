"""Offline artist-level contracts; no raster/font comparisons or real reports."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from matplotlib.figure import Figure

from eval.ablation import plot_ablation_figures
from eval.error_analysis import plot_error_analysis_figures, summarize_route_errors
import matplotlib.pyplot as plt


@pytest.fixture
def capture_save(monkeypatch, tmp_path):
    """Observe the actual artists at save time without writing a PNG."""
    captured = {}

    def save(figure, filename, *args, **kwargs):
        path = Path(filename)
        assert path.is_relative_to(tmp_path)
        assert plt.fignum_exists(figure.number)
        assert path.name not in captured
        captured[path.name] = figure

    monkeypatch.setattr(Figure, "savefig", save)
    return captured


@pytest.fixture
def caller_figure():
    """Check plot ownership while leaving unrelated caller figures alone."""
    before = set(plt.get_fignums())
    caller = plt.figure()
    expected = set(plt.get_fignums())
    try:
        yield expected
        assert set(plt.get_fignums()) == expected
    finally:
        # Cleanup even if an assertion exposes a production leak.
        for number in set(plt.get_fignums()) - before:
            plt.close(number)


def error_inputs():
    counts = np.array([[0, 2, 0, 1], [3, 0, 4, 0], [5, 6, 0, 7]])
    # Deliberately scramble both axes: production must restore tier/label order.
    matrix = pd.DataFrame(counts, index=[0, 1, 2], columns=[0, 1, 2, 3])
    matrix = matrix.loc[[2, 0, 1], [3, 1, 0, 2]]
    rows = [
        {"source": "mixed", "predicted_tier": pred, "label": label}
        for pred, label in [(0, 1), (0, 2), (2, 0), (1, 1)]
    ] + [
        {"source": "exact", "predicted_tier": 0, "label": 0},
        {"source": "missing", "predicted_tier": None, "label": 2},
        {"source": "missing", "predicted_tier": 1, "label": None},
    ]
    return counts, matrix, summarize_route_errors(rows)["by_source"]


def test_confusion_and_source_rate_artists(tmp_path, capture_save, caller_figure):
    counts, matrix, sources = error_inputs()
    paths = plot_error_analysis_figures(matrix, sources, tmp_path)
    assert set(paths) == {"confusion_matrix", "error_rates_by_source"}
    assert set(capture_save) == {path.name for path in paths.values()}
    figure = capture_save["confusion_matrix.png"]
    axis, colorbar = figure.axes
    assert axis.get_xlabel() == "True label"
    assert axis.get_ylabel() == "Predicted tier"
    assert colorbar.get_ylabel() == "Rows"
    np.testing.assert_array_equal(axis.get_xticks(), [0, 1, 2, 3])
    np.testing.assert_array_equal(axis.get_yticks(), [0, 1, 2])
    assert [t.get_text() for t in axis.get_xticklabels()] == ["0", "1", "2", "3"]
    assert [t.get_text() for t in axis.get_yticklabels()] == ["0", "1", "2"]
    assert len(axis.images) == 1
    np.testing.assert_array_equal(axis.images[0].get_array(), counts)
    assert len(axis.texts) == 12
    assert {text.get_position(): text.get_text() for text in axis.texts} == {
        (label, tier): str(counts[tier, label])
        for tier in range(3) for label in range(4)
    }

    axis = capture_save["error_rates_by_source.png"].axes[0]
    assert axis.get_xlabel() == "Source"
    assert axis.get_ylabel() == "Share of valid pairs (%)"
    assert [t.get_text() for t in axis.get_xticklabels()] == ["mixed", "exact", "missing"]
    assert [t.get_text() for t in axis.get_legend().get_texts()] == ["Under-route", "Over-route"]
    assert len(axis.containers) == 2
    for container, expected in zip(axis.containers, ([50, 0, np.nan], [25, 0, np.nan])):
        np.testing.assert_allclose([bar.get_height() for bar in container], expected, equal_nan=True)
    na = [text for text in axis.texts if text.get_text() == "N/A"]
    assert len(na) == 1
    assert na[0].get_position()[0] == 2
    assert na[0].get_transform() == axis.get_xaxis_transform()
    assert {"50.0%", "25.0%", "0.0%"} <= {t.get_text() for t in axis.texts}
    assert all(not plt.fignum_exists(fig.number) for fig in capture_save.values())


CASES = [
    ("train_size", "fraction", "accuracy", "Training group fraction", "Score", "Accuracy"),
    ("tier_count", "threshold", "local_cost_savings_usd", "Routing threshold τ",
     "Savings from local (USD)", "Two-tier cost − three-tier cost"),
    ("loso", "held_out_source", "apgr", "Held-out source", "Score", "APGR"),
    ("price_sensitivity", "pro_price_multiplier", "optimal_tau", "Pro price multiplier",
     "Optimal threshold τ", "Minimum-cost threshold"),
]


@pytest.mark.parametrize("case", CASES, ids=[case[0] for case in CASES])
@pytest.mark.parametrize("missing", [None, np.nan, pd.NA], ids=["None", "NaN", "pd.NA"])
def test_ablation_metric_gap_and_units(case, missing, tmp_path, capture_save, caller_figure):
    name, x, metric, xlabel, ylabel, legend = case
    categorical = name == "loso"
    # Numeric inputs are unsorted; undefined metric must stay at its sorted X.
    frame = pd.DataFrame({
        x: ["A", "B", "C"] if categorical else [1.0, 0.25, 0.5],
        metric: [0.8, missing, 0.6] if categorical else [0.6, 0.8, missing],
    }, dtype=object)
    paths = plot_ablation_figures({name: frame}, tmp_path)
    assert set(paths) == {name}
    figure = capture_save[f"{name}_ablation.png"]
    axis, = figure.axes
    assert (axis.get_xlabel(), axis.get_ylabel()) == (xlabel, ylabel)
    line, = axis.lines
    assert line.get_label() == legend
    assert [t.get_text() for t in axis.get_legend().get_texts()] == [legend]
    np.testing.assert_allclose(line.get_ydata(), [0.8, np.nan, 0.6], equal_nan=True)
    if categorical:
        assert list(line.get_xdata()) == ["A", "B", "C"]
        assert line.get_linestyle() == "None"
    else:
        np.testing.assert_allclose(line.get_xdata(), [0.25, 0.5, 1.0])
        assert line.get_linestyle() == "-"
    # Matplotlib's path must retain a break, not silently drop or zero-fill it.
    assert np.isnan(line.get_path().vertices[1, 1])
    assert not plt.fignum_exists(figure.number)


@pytest.mark.parametrize("case", CASES, ids=[case[0] for case in CASES])
def test_wholly_undefined_ablation_has_no_zero_line(case, tmp_path, capture_save, caller_figure):
    name, x, metric, xlabel, ylabel, _ = case
    frame = pd.DataFrame({x: ["A", "B", "C"] if name == "loso" else [0.25, 0.5, 1.0],
                          metric: [None, np.nan, pd.NA]}, dtype=object)
    plot_ablation_figures({name: frame}, tmp_path)
    figure = capture_save[f"{name}_ablation.png"]
    axis, = figure.axes
    assert (axis.get_xlabel(), axis.get_ylabel()) == (xlabel, ylabel)
    assert not axis.lines
    assert axis.get_legend() is None
    assert [t.get_text() for t in axis.texts] == ["No defined metrics"]
    assert not plt.fignum_exists(figure.number)


@pytest.mark.parametrize("kind,fail_at", [("errors", 1), ("errors", 2)] + [
    ("ablation", n) for n in range(1, 5)
])
def test_save_failure_closes_each_owned_figure(kind, fail_at, tmp_path, monkeypatch, caller_figure):
    figures = []

    def fail_save(figure, filename, *args, **kwargs):
        assert Path(filename).is_relative_to(tmp_path)
        assert plt.fignum_exists(figure.number)
        figures.append(figure)
        if len(figures) == fail_at:
            raise OSError("synthetic save failure")

    monkeypatch.setattr(Figure, "savefig", fail_save)
    with pytest.raises(OSError, match="synthetic save failure"):
        if kind == "errors":
            _, matrix, sources = error_inputs()
            plot_error_analysis_figures(matrix, sources, tmp_path)
        else:
            results = {
                name: pd.DataFrame({x: ["A"] if name == "loso" else [0.5], metric: [0.7]})
                for name, x, metric, *_ in CASES
            }
            plot_ablation_figures(results, tmp_path)
    assert len(figures) == fail_at
    assert all(not plt.fignum_exists(fig.number) for fig in figures)
    assert set(plt.get_fignums()) == caller_figure
