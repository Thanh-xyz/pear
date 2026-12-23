"""Fresh-kernel execution and saved-output parity for the AP542 notebook UI."""
import json
from pathlib import Path

import nbformat
import pandas as pd
import pytest
from nbclient import NotebookClient

from examples.learning_curve_source_coverage_offline import SOURCES, run_example

ROOT = Path(__file__).resolve().parents[1]
PATH = ROOT / "notebooks/learning_curve_source_coverage_offline.ipynb"


def evidence(notebook):
    codes = [c for c in notebook.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    # This notebook's saved artifact contains three HTML tables, not a PNG.
    # Table/evidence reproducibility must not depend on an unrelated image MIME
    # format; AP652 checks the actual rendered cells independently below.
    assert sum("text/html" in o.get("data", {}) for o in outputs) == 3
    lines = "\n".join(o.get("text", "") for o in outputs).splitlines()
    return json.loads(next(line.split("=", 1)[1] for line in lines
                           if line.startswith("AP565_EVIDENCE=")))


@pytest.fixture(scope="module")
def executed():
    saved = nbformat.read(PATH, as_version=4)
    nbformat.validate(saved)
    fresh = nbformat.from_dict(saved)
    for cell in fresh.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    # Block outbound connections inside the executing kernel (no data downloads/API).
    fresh.cells.insert(0, nbformat.v4.new_code_cell(
        "import socket\n"
        "def _deny_network(*args, **kwargs):\n"
        "    raise AssertionError('AP565 must stay offline')\n"
        "socket.socket.connect = _deny_network\n"
        "socket.create_connection = _deny_network\n"))
    NotebookClient(fresh, timeout=180, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT / "notebooks")}}).execute()
    return saved, fresh


def test_clean_execution_reproducibility_metadata(executed):
    saved, fresh = executed
    assert evidence(saved) == evidence(fresh)
    for notebook in (saved, fresh):
        assert notebook.metadata.synthetic_only is True
        assert notebook.metadata.review_status == "not_reviewed"
    payload = evidence(fresh)
    expected = run_example()
    assert payload["synthetic_only"] is True
    assert payload["review_status"] == "not_reviewed"
    assert payload["fixture_sha256"] == expected["fixture_sha256"]
    assert payload["panel_sha256"] == expected["evaluation_input_sha256"]
    source = "\n".join(c.source for c in saved.cells)
    assert "build_fixture()" in source and "run_example(seed=SEED)" in source
    assert "LogisticRegression(" not in source
    assert "run_train_size_ablation(" not in source


def test_tables_actual_membership_and_fixed_panel(executed):
    payload = evidence(executed[1])
    expected = run_example()
    coverage = pd.DataFrame(payload["coverage"]).drop(columns="evaluation_present")
    expected_coverage = pd.DataFrame(expected["source_coverage"])
    pd.testing.assert_frame_equal(coverage.reindex(columns=expected_coverage.columns),
                                  expected_coverage)
    budgets = pd.DataFrame(payload["budgets"])
    assert len(budgets) == 8
    assert len(coverage) == 24
    assert coverage.groupby(["branch", "fraction"]).size().eq(3).all()
    for branch, result in expected["branches"].items():
        rows = budgets.loc[budgets.branch.eq(branch)].to_dict("records")
        for row, manifest in zip(rows, result["manifests"], strict=True):
            assert row["requested_budget_pct"] == 100 * manifest["fraction"]
            assert row["n_train_rows"] == manifest["n_train_rows"]
            assert row["n_train_groups"] == manifest["n_train_groups"]
            assert row["train_group_ids"] == sorted({m["group_id"] for m in manifest["members"]})
            assert row["synthetic_accuracy"] == manifest["accuracy"]
    small = coverage.loc[coverage.branch.eq("source_discovery") & coverage.fraction.eq(.1)]
    assert set(small.loc[small.n_train_rows.eq(0), "source"]) == set(SOURCES[1:])
    evaluation = pd.DataFrame(expected["fixture"]["evaluation"])
    per_source = evaluation.groupby("source").size()
    assert coverage.n_eval_rows.eq(coverage.source.map(per_source)).all()
    assert coverage.n_eval_rows.gt(0).all()
    assert coverage.groupby(["branch", "fraction"]).n_eval_rows.sum().eq(len(evaluation)).all()
    panels = pd.DataFrame(payload["panels"])
    assert panels.n_eval_rows.eq(45).all()
    assert panels.evaluation_input_sha256.eq(payload["panel_sha256"]).all()
