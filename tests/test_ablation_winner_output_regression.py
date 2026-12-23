"""AP649: reconcile emitted tables and pre-PNG artists with prediction records."""
from copy import deepcopy
import hashlib
from io import StringIO
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/ablation_winner_optimism_offline.ipynb"
NOTEBOOK_HASH = "c12a434eebb0771c39a34fa2b3941a955e02a37487010bc4b2eafd24b1e20b82"
HARNESS_HASH = "d8db41ee771cb4a9ed7bb63e228c39b1c0edf8ae4deb77309f9c9fee5c9bf0e8"
MIME = "application/vnd.ap649+json"
ORDER = ["x_stump", "y_stump", "xy_stump", "xy_depth3"]

# Hooks observe actual display/fit/selector/savefig calls in the child kernel;
# no appended cell reads notebook variables to substitute for displayed data.
BOOTSTRAP = r'''
import socket, sys, pathlib
def _deny(*args, **kwargs):
    raise AssertionError("AP649 offline network forbidden")
socket.socket.connect = socket.socket.connect_ex = _deny
socket.create_connection = socket.getaddrinfo = _deny
_data_root = (pathlib.Path.cwd() / 'data').resolve()
def _audit(event, args):
    if event == 'open' and isinstance(args[0], (str, bytes)):
        path = pathlib.Path(args[0].decode() if isinstance(args[0], bytes) else args[0]).resolve()
        if path == _data_root or _data_root in path.parents:
            raise AssertionError('AP649 repository data IO forbidden')
sys.addaudithook(_audit)
import pandas as _pd
import IPython.display as _display
from matplotlib.figure import Figure as _Figure
from examples import ablation_winner_optimism_offline as _h
_display_original = _display.display
def _emit(value):
    _display_original({'application/vnd.ap649+json': value}, raw=True)
def _capture_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _pd.DataFrame):
            _emit({'kind': 'table', 'split': obj.to_json(orient='split', double_precision=15)})
        elif isinstance(obj, dict):
            _emit({'kind': 'summary', 'value': dict(obj)})
    return _display_original(*objects, **kwargs)
_display.display = _capture_display
_fit_original, _predict_original = _h.TrainOnlyTree.fit, _h.TrainOnlyTree.predict
_select_original, _run_original = _h.select_winner, _h.run_example
_fits, _predicts, _selections = [], [], []
_train, _selection, _evaluation = _h.make_fixture()
def _fit(self, frame):
    _pd.testing.assert_frame_equal(frame, _train)
    _fits.append(frame.id.tolist())
    return _fit_original(self, frame)
def _predict(self, frame):
    assert 'gold' not in frame
    assert frame.id.tolist() == _selection.id.tolist() + _evaluation.id.tolist()
    _predicts.append(frame.id.tolist())
    return _predict_original(self, frame)
def _select(scores, split, ids):
    ids = list(ids)
    _selections.append({'scores': dict(scores), 'split': split, 'ids': ids})
    return _select_original(scores, split, ids)
def _run(*args, **kwargs):
    result = _run_original(*args, **kwargs)
    _emit({'kind': 'run', 'result': result, 'fits': _fits,
           'predicts': _predicts, 'selections': _selections})
    return result
_h.TrainOnlyTree.fit, _h.TrainOnlyTree.predict = _fit, _predict
_h.select_winner, _h.run_example = _select, _run
_savefig_original = _Figure.savefig
def _savefig(self, *args, **kwargs):
    _emit({'kind': 'figure', 'axes': [{
        'xlabel': ax.get_xlabel(), 'ylabel': ax.get_ylabel(), 'title': ax.get_title(),
        'ticks': ax.get_xticks().tolist(),
        'ticklabels': [t.get_text() for t in ax.get_xticklabels()],
        'legend': [t.get_text() for t in ax.get_legend().get_texts()],
        'lines': [{'x': list(line.get_xdata()), 'y': list(line.get_ydata()),
                   'label': line.get_label()} for line in ax.lines]
    } for ax in self.axes]})
    return _savefig_original(self, *args, **kwargs)
_Figure.savefig = _savefig
'''


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, ensure_ascii=False,
                         allow_nan=False, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


@pytest.fixture(scope="module")
def captured():
    original = NOTEBOOK.read_bytes()
    assert hashlib.sha256(original).hexdigest() == NOTEBOOK_HASH
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    NotebookClient(nb, timeout=120, kernel_name="python3",
                   resources={"metadata": {"path": str(ROOT)}}).execute()
    assert NOTEBOOK.read_bytes() == original
    cells = [c for c in nb.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in cells)
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    assert sum("image/png" in o.get("data", {}) for o in outputs) == 1
    assert sum("text/html" in o.get("data", {}) for o in outputs) == 6
    return [o["data"][MIME] for o in outputs if MIME in o.get("data", {})]


def _frame(entry):
    return pd.read_json(StringIO(entry["split"]), orient="split", precise_float=True)


def _equal(actual, expected):
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False,
                                  check_exact=False, rtol=1e-12, atol=1e-12)


def _reconcile(entries):
    assert [e["kind"] for e in entries] == ["run"] + ["table"] * 6 + ["figure", "summary"]
    run, *rest = entries
    result = run["result"]
    provenance, sizes, ledger, selectors, fits, hashes = map(_frame, rest[:6])
    fixture = result["fixture"]
    assert result["synthetic_only"] is True
    assert result["fixture_sha256"] == _digest(fixture)
    _equal(provenance, pd.DataFrame([{
        "data_seed": 298, "fit_seed": 17, "fixture_sha256": _digest(fixture),
        "harness_sha256": HARNESS_HASH, "review_status": "not_reviewed", "synthetic_only": True}]))
    _equal(sizes, pd.DataFrame([
        {"split": s, "n_rows": len(fixture[s]),
         "n_groups": len({r["group_id"] for r in fixture[s]})}
        for s in ("train", "selection", "evaluation")]))
    assert sizes.n_rows.tolist() == [120, 13, 13]
    assert sizes.n_groups.tolist() == [60, 7, 7]
    ids = {s: [r["id"] for r in rows] for s, rows in fixture.items()}
    assert all(i.startswith("synthetic-" + s + "-") for s in ids for i in ids[s])
    for a, b in (("train", "selection"), ("train", "evaluation"), ("selection", "evaluation")):
        assert set(ids[a]).isdisjoint(ids[b])
    assert run["fits"] == [ids["train"]] * 4
    assert run["predicts"] == [ids["selection"] + ids["evaluation"]] * 4
    scores, metric_rows = {}, []
    predictions = result["predictions"]
    assert [(r["split"], r["variant"]) for r in predictions] == [
        (s, v) for s in ("selection", "evaluation") for v in ORDER]
    for p in predictions:
        split, variant, rows = p["split"], p["variant"], p["rows"]
        assert [r["id"] for r in rows] == ids[split]
        gold = {r["id"]: r["gold"] for r in fixture[split]}
        accuracy = sum(r["prediction"] == gold[r["id"]] for r in rows) / len(rows)
        scores[split, variant] = accuracy
        metric_rows.append(dict(split=split, variant=variant, accuracy=accuracy,
                                n=len(rows), predictions_sha256=_digest(rows)))
    _equal(pd.DataFrame(result["metrics"]), pd.DataFrame(metric_rows))
    _equal(hashes, pd.DataFrame(metric_rows)[["split", "variant", "n", "predictions_sha256"]])
    winner = max(ORDER, key=lambda v: scores["selection", v])
    invalid = max(ORDER, key=lambda v: scores["evaluation", v])
    selector_rows = []
    for index, (key, split, chosen) in enumerate([
        ("valid", "selection", winner), ("negative_control", "evaluation", invalid)]):
        expected_scores = {v: scores[split, v] for v in ORDER}
        assert run["selections"][index] == dict(scores=expected_scores, split=split, ids=ids[split])
        expected = dict(winner=chosen, accessed_split=split, accessed_ids=ids[split],
                        scores=expected_scores, tie_break="first in locked VARIANTS order",
                        negative_control=key == "negative_control",
                        selection_accuracy=scores["selection", chosen],
                        evaluation_accuracy=scores["evaluation", chosen])
        assert result["selectors"][key] == expected
        selector_rows.append(dict(selector=key, winner=chosen, accessed_split=split,
                                 n_accessed_ids=len(ids[split]),
                                 selection_accuracy=expected["selection_accuracy"],
                                 confirmatory_accuracy=expected["evaluation_accuracy"],
                                 negative_control=expected["negative_control"], tie_break=expected["tie_break"]))
    assert len(run["selections"]) == 2
    _equal(selectors, pd.DataFrame(selector_rows))
    fit_rows = result["fit_ledger"]
    assert [r["variant"] for r in fit_rows] == ORDER
    for row, cols in zip(fit_rows, (["x"], ["y"], ["x", "y"], ["x", "y"])):
        assert row["fit_ids"] == ids["train"]
        assert row["fit_input_sha256"] == _digest([
            {k: r[k] for k in ["id", *cols, "gold"]} for r in fixture["train"]])
        assert row["state_before_selectors_sha256"] == row["state_after_selectors_sha256"]
        assert len(row["state_before_selectors_sha256"]) == 64
    _equal(fits, pd.DataFrame(fit_rows).drop(columns="fit_ids"))
    expected_ledger = pd.DataFrame({
        "variant": ORDER,
        "confirmatory_accuracy": [scores["evaluation", v] for v in ORDER],
        "selection_accuracy": [scores["selection", v] for v in ORDER],
        "selection_delta_pp": [100 * (scores["selection", v] - scores["selection", ORDER[0]]) for v in ORDER],
        "confirmatory_delta_pp": [100 * (scores["evaluation", v] - scores["evaluation", ORDER[0]]) for v in ORDER],
        "n_selection": [13] * 4, "n_confirmatory": [13] * 4,
        "fixed_baseline": [v == ORDER[0] for v in ORDER],
        "selection_winner": [v == winner for v in ORDER]})
    _equal(ledger, expected_ledger)
    axes = rest[6]["axes"]
    assert len(axes) == 1
    ax = axes[0]
    assert ax["xlabel"] == "Locked feature/depth variant (selection winner frozen)"
    assert ax["ylabel"] == "Accuracy delta versus x_stump (percentage points)"
    assert ax["title"] == "AP298 fixed fixture: selection delta is not confirmatory evidence"
    assert ax["ticks"] == list(range(4))
    assert ax["ticklabels"] == [v + (" [winner; baseline]" if v == winner else "") for v in ORDER]
    labels = ["Selection (n=13 observations)", "Confirmatory synthetic (n=13 observations)",
              "Fixed x_stump baseline: 0 pp"]
    assert ax["legend"] == labels
    assert len(ax["lines"]) == 3
    for i, col in enumerate(("selection_delta_pp", "confirmatory_delta_pp")):
        assert ax["lines"][i]["x"] == list(range(4))
        assert ax["lines"][i]["y"] == pytest.approx(expected_ledger[col].tolist())
        assert ax["lines"][i]["label"] == labels[i]
    assert ax["lines"][2] == dict(x=[0, 1], y=[0, 0], label=labels[2])
    advantage = scores["evaluation", invalid] - scores["evaluation", winner]
    assert result["apparent_evaluation_advantage"] == pytest.approx(advantage)
    summary = rest[7]["value"]
    assert set(summary) == {"winner", "baseline", "selection_delta_pp", "confirmatory_delta_pp",
                            "winner_confirmation_minus_selection_pp", "apparent_evaluation_advantage",
                            "review_status", "cost_usd", "usage"}
    assert summary["winner"] == winner == "x_stump"
    assert summary["baseline"] == ORDER[0]
    for col in ("selection_delta_pp", "confirmatory_delta_pp"):
        assert summary[col] == pytest.approx(expected_ledger.set_index("variant").loc[winner, col])
    assert summary["winner_confirmation_minus_selection_pp"] == pytest.approx(
        100 * (scores["evaluation", winner] - scores["selection", winner]))
    assert summary["winner_confirmation_minus_selection_pp"] == pytest.approx(-300 / 13)
    assert summary["apparent_evaluation_advantage"] == pytest.approx(advantage)
    assert summary["review_status"] == "not_reviewed"
    assert summary["cost_usd"] is result["cost_usd"] is None
    assert summary["usage"] is result["usage"] is None


def test_clean_kernel_emitted_output_contract(captured):
    _reconcile(captured)


@pytest.mark.parametrize("mutation", ["winner", "swap_curves", "delta_units", "ledger",
                                     "negative_control", "fit_hash", "prediction_hash",
                                     "summary_drop", "summary_advantage"])
def test_corrupted_output_is_rejected(captured, mutation):
    entries = deepcopy(captured)
    if mutation == "winner":
        entries[-1]["value"]["winner"] = "xy_depth3"
    elif mutation == "swap_curves":
        lines = entries[-2]["axes"][0]["lines"]
        lines[0]["y"], lines[1]["y"] = lines[1]["y"], lines[0]["y"]
    elif mutation == "delta_units":
        lines = entries[-2]["axes"][0]["lines"]
        lines[1]["y"] = [y / 100 for y in lines[1]["y"]]
    elif mutation in ("ledger", "negative_control", "fit_hash", "prediction_hash"):
        index, field, value = {
            "ledger": (3, "confirmatory_delta_pp", 99),
            "negative_control": (4, "negative_control", False),
            "fit_hash": (5, "fit_input_sha256", "wrong"),
            "prediction_hash": (6, "predictions_sha256", "wrong")}[mutation]
        obj = json.loads(entries[index]["split"])
        row = 1 if mutation == "negative_control" else 0
        obj["data"][row][obj["columns"].index(field)] = value
        entries[index]["split"] = json.dumps(obj)
    else:
        field = {"summary_drop": "winner_confirmation_minus_selection_pp",
                 "summary_advantage": "apparent_evaluation_advantage"}[mutation]
        entries[-1]["value"][field] += 1
    with pytest.raises(AssertionError):
        _reconcile(entries)
