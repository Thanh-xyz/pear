"""AP584: reconcile objects actually displayed, not the AP507 print marker."""
from copy import deepcopy
from io import StringIO
import json
import math
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples import cache_cost_weighted_hits_offline as replay


MIME = "application/vnd.ap584+json"
FIXTURE_SHA256 = "c4f765f17e56bbaa5ee6193f24dd3a760ee907c6d7e215cc5f14c33f9469b320"

# Installed in the child kernel before any notebook imports. Capture the exact
# display arguments before pandas' HTML/text formatting or truncation loses data.
BOOTSTRAP = '''
import socket
def _ap584_no_network(*args, **kwargs):
    raise RuntimeError("AP584 network forbidden")
socket.create_connection = _ap584_no_network
socket.socket.connect = _ap584_no_network
socket.socket.connect_ex = _ap584_no_network
try:
    socket.create_connection(("192.0.2.1", 443))
except RuntimeError as exc:
    assert str(exc) == "AP584 network forbidden"
else:
    raise AssertionError("network guard missing")
import IPython.display as _ap584_display_module
import pandas as _ap584_pd
_ap584_original_display = _ap584_display_module.display
def _ap584_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, (_ap584_pd.DataFrame, _ap584_pd.Series)):
            _ap584_original_display({"application/vnd.ap584+json": {
                "kind": type(obj).__name__,
                "split": obj.to_json(orient="split", double_precision=15)
            }}, raw=True)
    return _ap584_original_display(*objects, **kwargs)
_ap584_display_module.display = _ap584_display
'''


@pytest.fixture(scope="module")
def executed_outputs():
    root = Path(__file__).resolve().parents[1]
    path = root / "notebooks/cache_cost_weighted_hits_offline.ipynb"
    original = path.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
    nb.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    nb.cells.append(nbformat.v4.new_code_cell('''
_ap584_original_display({"application/vnd.ap584+json": {
    "kind": "snapshot", "result": result,
    "ledger": ledger.to_json(orient="split", double_precision=15),
    "summary": summary.to_json(orient="split", double_precision=15)
}}, raw=True)
'''))
    NotebookClient(nb, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(root)}}).execute()
    assert path.read_bytes() == original, "Run All must not write the notebook"
    outputs = [out for cell in nb.cells if cell.cell_type == "code" for out in cell.outputs]
    assert not any(out.output_type == "error" for out in outputs)
    assert any("image/png" in out.get("data", {}) for out in outputs)
    return outputs


def _frame(split):
    return pd.read_json(StringIO(split), orient="split", precise_float=True)


def _equal(actual, expected):
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False,
                                  check_exact=False, rtol=1e-12, atol=1e-15)


def _reconcile(outputs):
    captured = [out["data"][MIME] for out in outputs if MIME in out.get("data", {})]
    assert [entry["kind"] for entry in captured] == ["Series", "DataFrame", "DataFrame", "snapshot"]
    assumptions, shown_summary, shown_preview, snapshot = captured
    expected = replay.run_replay()
    result = snapshot["result"]
    assert result == expected
    assert result["fixture_sha256"] == replay.digest(replay.make_schedules()) == FIXTURE_SHA256
    assert result["seed"] == 507
    assert result["assumptions"]["api_price_usd"] is None
    assert "modeled synthetic" in result["assumptions"]["cost_latency"]
    displayed_assumptions = json.loads(assumptions["split"])
    assert dict(zip(displayed_assumptions["index"], displayed_assumptions["data"])) == expected["assumptions"]
    ledger = _frame(snapshot["ledger"])
    summary = _frame(snapshot["summary"])
    _equal(ledger, pd.DataFrame(expected["ledger"]))
    _equal(summary, pd.DataFrame(expected["summary"]))
    summary_columns = ["scenario", "requests", "hits", "hit_rate", "cost_weighted_hit_rate",
                       "baseline_usd", "actual_usd", "overhead_usd", "savings_usd",
                       "naive_hit_rate_estimate_usd"]
    preview_columns = ["scenario", "request_id", "group", "hit", "lookup_kind",
                       "counterfactual_solve_usd", "actual_solve_usd", "overhead_usd",
                       "actual_total_usd", "actual_total_ms", "review_status"]
    # Exact column contracts also lock USD (not cents/ms) as the monetary unit.
    _equal(_frame(shown_summary["split"]), summary[summary_columns])
    _equal(_frame(shown_preview["split"]), ledger[preview_columns].head(6))
    assert len(ledger) == 16 and len(summary) == 2
    assert set(ledger.review_status) == {"not_reviewed"}
    for row in summary.to_dict("records"):
        part = ledger[ledger.scenario == row["scenario"]]
        baseline = math.fsum(part.counterfactual_solve_usd)
        actual = math.fsum(part.actual_total_usd)
        overhead = math.fsum(part.overhead_usd)
        avoided = math.fsum(part.counterfactual_solve_usd - part.actual_solve_usd)
        for field, value in {"baseline_usd": baseline, "actual_usd": actual,
                             "overhead_usd": overhead, "avoided_usd": avoided,
                             "savings_usd": baseline - actual,
                             "cost_weighted_hit_rate": avoided / baseline,
                             "savings_fraction": (baseline - actual) / baseline}.items():
            assert row[field] == pytest.approx(value, rel=1e-12, abs=1e-15)
        assert row["savings_usd"] == pytest.approx(avoided - overhead, abs=1e-15)
        assert row["requests"] == len(part) == 8
        assert row["hits"] == int(part.hit.sum()) == 2
        assert row["hit_rate"] == part.hit.mean() == 0.25
        assert row["savings_usd"] == pytest.approx(
            {"cheap_hits": 0.0012, "expensive_hits": 0.0172}[row["scenario"]],
            rel=1e-12, abs=1e-15)


def test_clean_kernel_run_all(executed_outputs):
    _reconcile(executed_outputs)


@pytest.mark.parametrize("table,field", [(1, "savings_usd"), (2, "actual_total_usd")])
def test_wrong_display_fails_with_unchanged_marker(executed_outputs, table, field):
    outputs = deepcopy(executed_outputs)
    captured = [out["data"][MIME] for out in outputs if MIME in out.get("data", {})]
    split = json.loads(captured[table]["split"])
    split["data"][0][split["columns"].index(field)] += 0.01
    captured[table]["split"] = json.dumps(split)
    # The original hard-coded success text survives, but is insufficient evidence.
    assert any("AP507_RECONCILED" in out.get("text", "") for out in outputs)
    with pytest.raises(AssertionError):
        _reconcile(outputs)
