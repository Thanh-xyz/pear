"""Independent hand tables and saved-output acceptance for the AP410 UI."""
from pathlib import Path

import nbformat
import pytest

from notebooks.route_label3_denominators_view import build_views, render_table

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/route_label3_denominators_offline.ipynb"


def test_independent_counts_and_all_matrix_axes():
    views = build_views()
    assert views["matrices"]["full"].values.tolist() == [[1, 1, 2, 1], [1, 1, 1, 1], [1, 1, 1, 1]]
    expected = {"full": (13, 16, 3), "empty": (0, 0, 0),
                "only_unknown": (0, 3, 3), "only_label3": (3, 3, 0),
                "solvable": (10, 10, 0), "solvable_plus_unknown": (10, 13, 3),
                "solvable_plus_label3": (13, 13, 0)}
    coverage = views["coverage"].query("scope == 'overall'").set_index("scenario")
    for name, (valid, total, excluded) in expected.items():
        row = coverage.loc[name]
        assert (row.numerator, row.denominator, row.excluded_rows) == (valid, total, excluded)
        assert row.rate == valid / total if total else row.rate is None
        matrix = views["matrices"][name]
        assert list(matrix.index) == [0, 1, 2]
        assert list(matrix.columns) == [0, 1, 2, 3]
        assert matrix.values.sum() == valid


@pytest.mark.parametrize("basis,denominator", [("all_valid_pairs", 13), ("conditional_solvable_pairs", 10)])
def test_fraction_tables_match_hand_counts(basis, denominator):
    fractions = build_views()["fractions"]
    full = fractions.query("scenario == 'full' and scope == 'overall' and basis == @basis").set_index("route")
    for route, numerator in {"exact": 3, "under_route": 4, "over_route": 3}.items():
        row = full.loc[route]
        assert (row.numerator, row.denominator, row.rate) == (numerator, denominator, numerator / denominator)
    if basis == "all_valid_pairs":
        assert full.loc["unsolvable_label3", "numerator"] == 3
    else:
        assert "unsolvable_label3" not in full.index


def test_null_rendering_and_nonmonotonic_witness():
    views = build_views()
    zero = views["fractions"].query("denominator == 0")
    # Overall empty/unknown contribute 14, label3 conditional contributes 3,
    # and full's unknown source contributes another 7 undefined fractions.
    assert len(zero) == 24
    assert all(rate is None for rate in zero.rate)
    assert "unknown/null" in render_table(zero).to_html()
    witness = views["witness"].iloc[0]
    assert (witness.label, witness.predicted_tier) == (0, 2)
    assert witness.correct_local is True and witness.correct_pro is False
    assert witness.review_status == "not_reviewed"


def test_notebook_has_executed_error_free_saved_tables():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    code = [cell for cell in nb.cells if cell.cell_type == "code"]
    assert len(code) == 5
    assert [cell.execution_count for cell in code] == list(range(1, 6))
    outputs = [output for cell in code for output in cell.outputs]
    assert not any(output.output_type == "error" for output in outputs)
    html = "\n".join(output.get("data", {}).get("text/html", "") for output in outputs)
    assert html.count("<table") == 10
    for text in ("unknown/null", "all_valid_pairs", "conditional_solvable_pairs", "only_unknown", "only_label3", "not_reviewed"):
        assert text in html
