"""AP6072: display names must not leak internal tagged grouping identities."""
from copy import deepcopy

import pandas as pd
import pytest

from eval.route_error_impact import summarize_route_error_impact


@pytest.mark.parametrize("source_col", ["source", "origin"])
def test_source_identity_preserves_missing_literal_collision(source_col):
    rows = [
        {source_col: source, "predicted_tier": 0, "label": 1}
        for source in (None, float("nan"), pd.NA, "<missing>", "A")
    ]
    original = deepcopy(rows)
    result = summarize_route_error_impact(rows, source_col=source_col)
    for name in ("by_source", "by_source_label"):
        table = result[name]
        assert table["source"].tolist() == ["<missing>", "<missing>", "A"]
        assert table["source_is_missing"].tolist() == [True, False, False]
        assert table["n_total"].tolist() == [3, 1, 1]
        assert table["under_route"].tolist() == [3, 1, 1]
    assert "source_is_missing" not in result["by_label"].columns
    assert result["overall"]["n_total"] == 5
    assert rows[0] == original[0]
    assert rows[2][source_col] is pd.NA
    assert rows[3:] == original[3:]


def test_empty_source_tables_keep_explicit_display_schema():
    result = summarize_route_error_impact([])
    for name in ("by_source", "by_source_label"):
        assert result[name].empty
        assert "source_is_missing" in result[name].columns
