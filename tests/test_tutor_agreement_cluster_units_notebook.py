"""AP589: reconcile displayed AP506 bootstrap tables, not text markers."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile

import nbformat
from nbclient import NotebookClient
from jupyter_client import KernelManager
from jupyter_client.kernelspec import KernelSpec
import pandas as pd
import pytest

from examples import tutor_agreement_cluster_units_offline as replay

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/tutor_agreement_cluster_units_offline.ipynb"
MIME = "application/vnd.ap589+json"

# Prepend only in memory: forbid network before any notebook import and capture
# objects passed to display, while retaining their normal HTML/text rendering.
BOOTSTRAP = '''
import socket
def _ap589_no_network(*args, **kwargs):
    raise RuntimeError("AP589 network forbidden")
socket.create_connection = _ap589_no_network
socket.socket.connect = _ap589_no_network
socket.socket.connect_ex = _ap589_no_network
try:
    socket.create_connection(("192.0.2.1", 443))
except RuntimeError as exc:
    assert str(exc) == "AP589 network forbidden"
else:
    raise AssertionError("network guard missing")
import IPython.display as _ap589_display_module
import pandas as _ap589_pd
_ap589_original_display = _ap589_display_module.display
def _ap589_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _ap589_pd.DataFrame):
            _ap589_original_display({"application/vnd.ap589+json": {
                "kind": "DataFrame",
                "split": obj.to_json(orient="split", double_precision=15)
            }}, raw=True)
    return _ap589_original_display(*objects, **kwargs)
_ap589_display_module.display = _ap589_display
'''


@pytest.fixture(scope="module")
def executed_outputs():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    with tempfile.TemporaryDirectory(prefix="ap506-kernel-") as directory:
        km = KernelManager()
        km._kernel_spec = KernelSpec(
            argv=[sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
            display_name="AP506 temporary", language="python", resource_dir=directory)
        client = NotebookClient(nb, km=km, timeout=180,
                                resources={"metadata": {"path": str(ROOT)}})
        try:
            client.execute()
        finally:
            if km.has_kernel:
                km.shutdown_kernel(now=True)
    outputs = [o for c in nb.cells if c.cell_type == "code" for o in c.outputs]
    assert NOTEBOOK.read_bytes() == original, "Run All must not write the notebook"
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("text/html" in o.get("data", {}) for o in outputs) == 3
    assert all(c.execution_count is not None for c in nb.cells if c.cell_type == "code")
    return outputs


@pytest.fixture(scope="module")
def expected_tables():
    result = replay.run_demo()
    packet, human, judge = replay.build_fixture()
    frame = replay.paired_frame(packet, human, judge)
    assert len(frame) == result["n_rating_pairs"] == 64
    assert frame.id.nunique() == result["n_unique_questions"] == 16
    assert frame.groupby("id").config.nunique().eq(4).all()
    assert all(item["review_status"] == "not_reviewed" for item in packet["items"])
    frame["human_fixture"] = 3
    return (
        pd.DataFrame([{k: v for k, v in result.items() if k != "summary"}])
        .T.rename(columns={0: "value"}),
        pd.DataFrame(result["summary"]),
        pd.DataFrame(replay.bootstrap_summary(frame, n_bootstrap=50)),
    )


def _captures(outputs):
    return [out["data"][MIME] for out in outputs if MIME in out.get("data", {})]


def _reconcile(outputs, expected_tables):
    captured = _captures(outputs)
    assert [entry["kind"] for entry in captured] == ["DataFrame"] * 3
    tables = [pd.DataFrame(**json.loads(entry["split"])) for entry in captured]
    for actual, expected in zip(tables, expected_tables):
        # Exact column/index order locks metric, unit and CI bound alignment.
        pd.testing.assert_frame_equal(actual, expected, check_dtype=False,
                                      check_exact=False, rtol=1e-12, atol=1e-15)
    provenance, summary, null_control = tables
    assert provenance.loc["n_rating_pairs", "value"] == 64
    assert provenance.loc["n_unique_questions", "value"] == 16
    assert provenance.loc["review_status", "value"] == "not_reviewed"
    assert provenance.loc["seed", "value"] == replay.SEED == 506
    assert provenance.loc["fixture_sha256", "value"] == expected_tables[0].loc[
        "fixture_sha256", "value"]
    for table, count in ((summary, 1000), (null_control, 50)):
        assert set(zip(table.metric, table.unit)) == {
            (metric, unit) for metric in ("pearson", "spearman")
            for unit in ("row", "question")}
        assert len(table) == 4
        assert table.n_bootstrap.eq(count).all()
        assert table.n_valid.add(table.n_undefined).eq(count).all()
        assert table.n_rating_pairs.eq(64).all()
        assert table.n_unique_questions.eq(16).all()
        assert table.criterion.eq(replay.CRITERION).all()
    for metric in ("pearson", "spearman"):
        rows = summary.loc[summary.metric.eq(metric)].set_index("unit")
        assert rows.loc["row", "estimate"] == rows.loc["question", "estimate"]
        # A locked synthetic witness only, not a universal CI-width theorem.
        assert rows.loc["question", "ci95_width"] > rows.loc["row", "ci95_width"]
    assert (summary.ci95_high - summary.ci95_low).to_numpy() == pytest.approx(
        summary.ci95_width.to_numpy(), abs=1e-14)
    assert null_control[["estimate", "ci95_low", "ci95_high", "ci95_width"]].isna().all().all()
    assert null_control.n_valid.eq(0).all()
    assert null_control.n_undefined.eq(50).all()


def test_clean_run_all(executed_outputs, expected_tables):
    _reconcile(executed_outputs, expected_tables)


@pytest.mark.parametrize("table,field", [(1, "unit"), (1, "ci95_low"),
                                         (2, "estimate"), (2, "ci95_high")])
def test_wrong_display_fails_with_unchanged_markers(executed_outputs, expected_tables,
                                                   table, field):
    outputs = deepcopy(executed_outputs)
    entry = _captures(outputs)[table]
    split = json.loads(entry["split"])
    column = split["columns"].index(field)
    if field == "unit":
        # Swap row/question labels, retaining every marker and numeric value.
        for row in split["data"]:
            row[column] = {"row": "question", "question": "row"}[row[column]]
    else:
        split["data"][0][column] = (split["data"][0][column] or 0) + 0.125
    entry["split"] = json.dumps(split)
    # All normal HTML, printed counts, null JSON and explanatory markers survive.
    assert [o for o in outputs if MIME not in o.get("data", {})] == [
        o for o in executed_outputs if MIME not in o.get("data", {})]
    with pytest.raises(AssertionError):
        _reconcile(outputs, expected_tables)
