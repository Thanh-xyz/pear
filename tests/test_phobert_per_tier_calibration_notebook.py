"""AP586: clean child-kernel Run All, checking displayed AP515 data/artists."""
from copy import deepcopy
import hashlib
from io import StringIO
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

from examples import phobert_per_tier_calibration_offline as control


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/phobert_per_tier_calibration_offline.ipynb"
MIME = "application/vnd.ap586+json"
NOTEBOOK_SHA256 = "542a6688e319ea07bd797c17e54c1ddb8dd5bfaae003db2630b16722cd763681"

# This runs BEFORE any notebook import, in a fresh kernel (not pytest's process).
# Capture savefig's artists and the exact objects passed to display, not globals
# which could be correct even when a presentation cell shows the wrong object.
BOOTSTRAP = '''
import socket, builtins
def _no_network(*args, **kwargs):
    raise AssertionError("AP586 network forbidden")
socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.create_connection = _no_network
socket.getaddrinfo = _no_network
try:
    socket.create_connection(("192.0.2.1", 443))
except AssertionError as exc:
    assert str(exc) == "AP586 network forbidden"
else:
    raise AssertionError("network guard missing")
_original_import = builtins.__import__
def _offline_import(name, *args, **kwargs):
    if name.split(".")[0] in {"torch", "transformers", "huggingface_hub", "requests", "httpx"}:
        raise AssertionError("AP586 model/live import forbidden: " + name)
    return _original_import(name, *args, **kwargs)
builtins.__import__ = _offline_import
import hashlib, json
from pathlib import Path
import pandas as pd
import IPython.display as _display_module
from matplotlib.figure import Figure
_display = _display_module.display
def _emit(payload):
    _display({"application/vnd.ap586+json": payload}, raw=True)
def _capture_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, pd.DataFrame):
            _emit({"kind": "table", "split": obj.to_json(orient="split", double_precision=15)})
        elif isinstance(obj, dict):
            _emit({"kind": "manifest", "value": obj})
        elif isinstance(obj, _display_module.Image):
            _emit({"kind": "image", "sha256": hashlib.sha256(obj.data).hexdigest()})
    return _display(*objects, **kwargs)
_display_module.display = _capture_display
_savefig = Figure.savefig
def _capture_savefig(fig, *args, **kwargs):
    value = _savefig(fig, *args, **kwargs)
    axes = []
    for ax in fig.axes:
        axes.append(dict(xlabel=ax.get_xlabel(), ylabel=ax.get_ylabel(),
                         xlim=list(ax.get_xlim()), ylim=list(ax.get_ylim()), title=ax.get_title(),
                         legend=[t.get_text() for t in ax.get_legend().get_texts()],
                         lines=[dict(label=l.get_label(), x=list(l.get_xdata()),
                                     y=list(l.get_ydata())) for l in ax.lines],
                         counts=[dict(text=t.get_text(), xy=list(t.xy)) for t in ax.texts]))
    _emit({"kind": "figure", "axes": axes,
           "sha256": hashlib.sha256(Path(args[0]).read_bytes()).hexdigest()})
    return value
Figure.savefig = _capture_savefig
from examples import phobert_per_tier_calibration_offline as _control
_export = _control.export_control
def _redirect_export(output_dir, result=None):
    target = Path(EXPORT_DIR)
    summary, bins = _export(target, result)
    _emit({"kind": "export", "path": str(target),
           "result": json.loads((target / "results.json").read_text())})
    return summary, bins
_control.export_control = _redirect_export
'''


@pytest.fixture(scope="module")
def executed_outputs(tmp_path_factory):
    original = NOTEBOOK.read_bytes()
    assert hashlib.sha256(original).hexdigest() == NOTEBOOK_SHA256
    nb = nbformat.reads(original.decode(), as_version=4)
    nbformat.validate(nb)
    n_code = sum(cell.cell_type == "code" for cell in nb.cells)
    target = tmp_path_factory.mktemp("ap586")
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        "EXPORT_DIR = " + repr(str(target)) + "\n" + BOOTSTRAP))
    # The original image cell uses `out`; redirect only that runtime variable,
    # without changing any notebook source or data/plotting presentation cell.
    first = next(i for i, c in enumerate(nb.cells[1:], 1) if c.cell_type == "code")
    nb.cells.insert(first + 1, nbformat.v4.new_code_cell("out = Path(EXPORT_DIR)"))
    try:
        NotebookClient(nb, timeout=120, kernel_name="python3",
                       resources={"metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original
    code = [c for c in nb.cells if c.cell_type == "code"]
    assert len(code) == n_code + 2
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [o for c in code for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert any("text/html" in o.get("data", {}) for o in outputs)
    assert any("image/png" in o.get("data", {}) for o in outputs)
    captures = [o.data[MIME] for o in outputs if MIME in o.get("data", {})]
    exported = next(c for c in captures if c["kind"] == "export")
    assert exported["path"] == str(target)
    assert (target / "reliability.png").is_file()
    return captures


def _frame(split):
    return pd.read_json(StringIO(split), orient="split", precise_float=True)


def _reconcile(captures):
    assert [c["kind"] for c in captures] == [
        "figure", "export", "manifest", "table", "table", "image"]
    figure, exported, manifest, shown_summary, shown_bins, image = captures
    expected = control.run_control()
    # JSON normalizes the manifest's composition tuples to lists.
    assert exported["result"] == json.loads(json.dumps(expected))
    assert manifest["value"] == exported["result"]["manifest"]
    assert manifest["value"]["synthetic_only"] is True
    assert manifest["value"]["review_status"] == "not_reviewed"
    assert manifest["value"]["seed"] is None
    assert manifest["value"]["fixture_sha256"] == control.fixture_hash(control.make_fixture())
    summary, bins = control.tables(expected)
    for actual, reference in [(shown_summary, summary.round(5)),
                              (shown_bins, bins.loc[bins["count"] > 0].round(5))]:
        pd.testing.assert_frame_equal(_frame(actual["split"]), reference,
                                      check_dtype=False, check_exact=False,
                                      rtol=1e-12, atol=1e-15)
    pooled = _frame(shown_summary["split"]).query('tier == "pooled"')
    assert pooled.n_valid.tolist() == [24, 40]
    assert pooled.n_questions.tolist() == [9, 9]
    np.testing.assert_allclose(pooled.ece, [0, 0.1], atol=1e-15)
    np.testing.assert_allclose(pooled.brier, [3/16, 11/80], atol=1e-15)
    assert set(summary.unit) == {"question-tier copies"}
    assert figure["sha256"] == image["sha256"]
    assert len(figure["axes"]) == 1
    ax = figure["axes"][0]
    assert ax["xlabel"] == "Mean Predicted Probability (0–1)"
    assert ax["ylabel"] == "Empirical Positive Fraction (0–1)"
    assert ax["xlim"] == [0, 1] and ax["ylim"] == [0, 1.02]
    assert "SYNTHETIC" in ax["title"] and "question-tier copies" in ax["title"]
    assert "Missing pairs excluded; no fit / threshold selection" in ax["title"]
    identity, *curves = ax["lines"]
    assert identity["label"] == "Perfect calibration (y = x)"
    assert identity["x"] == identity["y"] == [0, 1]
    plotted = [r for r in expected["runs"]
               if r["scenario"] == "balanced" or r["tier"] == "pooled"]
    assert len(curves) == len(plotted) == len(ax["counts"]) == 5
    for line, count, run in zip(curves, ax["counts"], plotted):
        label = (f"{run['tier']} / {run['scenario']} pairs (ECE={run['ece']:.4f}, "
                 f"Brier={run['brier']:.4f}, n={run['n_valid']})")
        assert line["label"] == label
        nonempty = [b for b in run["bins"] if b["count"] > 0]
        np.testing.assert_allclose(line["x"], [b["mean_pred"] for b in nonempty])
        np.testing.assert_allclose(line["y"], [b["frac_pos"] for b in nonempty])
        assert count == {"text": f"n={run['n_valid']}",
                         "xy": [nonempty[0]["mean_pred"], nonempty[0]["frac_pos"]]}
    assert ax["legend"] == [line["label"] for line in ax["lines"]]


def test_clean_kernel_actual_display_and_reliability(executed_outputs):
    _reconcile(executed_outputs)


@pytest.mark.parametrize("kind", ["summary", "bins", "coordinate"])
def test_corrupted_presentation_fails_while_harness_stays_correct(executed_outputs, kind):
    captures = deepcopy(executed_outputs)
    if kind == "coordinate":
        captures[0]["axes"][0]["lines"][1]["y"][0] += 0.125
    else:
        table = captures[3 if kind == "summary" else 4]
        split = json.loads(table["split"])
        field = "ece" if kind == "summary" else "frac_pos"
        split["data"][0][split["columns"].index(field)] += 0.125
        table["split"] = json.dumps(split)
    # Export/result and provenance remain pristine: neither is sufficient proof
    # that the data presented to the notebook reader was correct.
    assert captures[1] == executed_outputs[1]
    assert captures[2] == executed_outputs[2]
    with pytest.raises(AssertionError):
        _reconcile(captures)
