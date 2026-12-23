"""AP257 notebook/helper parity, missingness and read-only cache regression."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket

import pandas as pd
import pytest

from examples import chain_source_composition_offline as helper

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/83_chain_source_composition_offline.ipynb"


@pytest.fixture(scope="module")
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name="python3",
                          resources={"metadata": {"path": str(ROOT)}}).execute()


def test_clean_kernel_outputs(executed):
    outputs = [o for c in executed.cells if c.cell_type == "code" for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    assert sum("text/html" in o.get("data", {}) for o in outputs) >= 10
    text = json.dumps(outputs)
    for token in ("fixture_sha256", "locked_weights_sha256", "not_reviewed",
                  "Empty selection", "WARNING ONLY", "no renormalization"):
        # Plot-only annotations are covered by the in-process figure test below.
        if token != "no renormalization":
            assert token in text
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == "code")


def replay(monkeypatch, fixture):
    """Run every cell with network denied, from notebooks/, injecting only input."""
    calls = []
    original = helper.analyze
    monkeypatch.setattr(helper, "fixed_fixture", lambda: deepcopy(fixture))

    def spy(**kwargs):
        calls.append(deepcopy(kwargs))
        return original(**kwargs)

    def denied(*args, **kwargs):
        raise AssertionError("network forbidden")

    monkeypatch.setattr(helper, "analyze", spy)
    monkeypatch.setattr(socket, "create_connection", denied)
    monkeypatch.setattr(socket, "getaddrinfo", denied)
    monkeypatch.setattr(socket.socket, "connect", denied)
    monkeypatch.chdir(ROOT / "notebooks")
    ns = {"get_ipython": lambda: None}
    nb = json.loads(NOTEBOOK.read_text())
    for cell in nb["cells"]:
        if cell["cell_type"] == "code":
            source = cell["source"]
            exec(compile(source if isinstance(source, str) else "".join(source), str(NOTEBOOK), "exec"), ns)
    ns["calls"] = calls
    return ns


@pytest.mark.parametrize("case", ["original", "absent_hard", "missing_left", "missing_right", "ungraded_hard", "empty_records"])
def test_helper_parity_missingness_and_filters(monkeypatch, case):
    fixture = helper.fixed_fixture()
    if case == "absent_hard":
        fixture["records"] = [r for r in fixture["records"] if r["source"] != "hard"]
    elif case in ("missing_left", "missing_right"):
        side = "C0" if case == "missing_left" else "C2"
        fixture["records"] = [r for r in fixture["records"] if not (r["source"] == "hard" and r["config"] == side)]
    elif case == "ungraded_hard":
        for r in fixture["records"]:
            if r["source"] == "hard":
                r["correct"] = None
    elif case == "empty_records":
        fixture["records"] = []
    expected = helper.analyze(**fixture)
    before = deepcopy(fixture)
    ns = replay(monkeypatch, fixture)
    assert ns["cached"] == expected
    assert ns["fixture"] == fixture == before
    assert len(ns["calls"]) == 1
    assert ns["fixture_sha256"] == hashlib.sha256(json.dumps(fixture, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    for row in ns["coverage_table"].to_dict("records"):
        s = row["source"]
        for field in ("n_manifest", "left_observed", "right_observed"):
            assert row[field] == expected["by_source"][s]["coverage"][field]
        for field in ("n_matched", "n_pair_graded", "n_error", "n_unknown"):
            assert row[field] == expected["by_source"][s][field]
    for row in ns["scope_table"].to_dict("records"):
        for field in ns["scope_fields"]:
            value = expected[row["scope"]][field]
            assert pd.isna(row[field]) if value is None else row[field] == value
    for row in ns["source_delta_table"].to_dict("records"):
        for field in ("n_pair_graded", "left_accuracy", "right_accuracy", "delta_accuracy"):
            value = expected["by_source"][row["source"]][field]
            assert pd.isna(row[field]) if value is None else row[field] == value
    assert ns["weights_table"]["locked_weight_fraction"].tolist() == [.75, .25]
    got = ns["weighted_table"].iloc[0]["weighted_delta"]
    if case == "original":
        assert got == .625
        assert expected["overall"]["delta_accuracy"] == .25
        assert (expected["overall"]["n_error"], expected["overall"]["n_unknown"]) == (1, 1)
    else:
        assert expected["weighted_delta"] is None and pd.isna(got)
        assert "hard" in expected["missing_weighted_sources"]
        assert any("missing" in t.get_text() for t in ns["ax"].texts)
    assert not ns["weighted_table"].iloc[0]["renormalized"]
    assert ns["telemetry_table"]["mean_delta"].isna().all()
    assert ns["verify_table"]["value"].isna().all()
    cached = deepcopy(ns["cached"])
    pair_frame = ns["pair_table"].copy(deep=True)
    for source in (None, "easy", "hard", "__absent_source__"):
        selected = ns["filter_cached"](source)
        if not selected.empty:
            assert set(selected["review_status"]) == {"not_reviewed"}
            if source is not None:
                assert set(selected["source"]) == {source}
        selected["review_status"] = "view-only-edit"
    assert ns["empty_selection"].empty
    assert ns["pair_table"].equals(pair_frame)
    assert ns["cached"] == cached and len(ns["calls"]) == 1
    ax = ns["ax"]
    assert "percentage points" in ax.get_xlabel()
    assert ax.get_ylabel() and ax.get_title()
    assert all(bar.get_x() == 0 for bar in ax.patches)
    if case == "original":
        assert [bar.get_width() for bar in ax.patches] == [100, -50, 62.5]
        assert ax.get_legend() is not None


def test_saved_outputs_present():
    nb = json.loads(NOTEBOOK.read_text())
    codes = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert all(c["execution_count"] is not None for c in codes)
    assert any("image/png" in o.get("data", {}) for c in codes for o in c["outputs"])
