import json
from copy import deepcopy
from pathlib import Path

import nbformat
import numpy as np
import pandas as pd
import pytest
from nbclient import NotebookClient

from notebooks.feature_group_interaction_view import (
    classifier_factory, interaction_contrasts, make_fixture, run_experiment, run_scenario,
)


def test_contrast_formula():
    result = interaction_contrasts(dict(M00=.2, M10=.5, M01=.4, M11=.9))
    assert result["interaction"] == pytest.approx(.2)
    assert result["manual_with_source"] == pytest.approx(.5)
    assert result["manual_without_source"] == pytest.approx(.3)
    assert result["source_with_manual"] == pytest.approx(.4)
    assert result["source_without_manual"] == pytest.approx(.2)


@pytest.mark.parametrize("scenario", ["redundant_signal", "embedding_sufficient"])
def test_controls_and_invariants(scenario):
    train, evaluation, embeddings = make_fixture(scenario)
    for column in ("id", "group_id", "question"):
        assert set(train[column]).isdisjoint(evaluation[column])
    assert set(train.review_status) == {"not_reviewed"}
    result = run_scenario(scenario, train, evaluation, embeddings)
    permuted = run_scenario(scenario, train.sample(frac=1, random_state=8),
                            evaluation.sample(frac=1, random_state=9), embeddings)
    assert result["predictions"] == permuted["predictions"]
    assert result["fixture_sha256"] == permuted["fixture_sha256"]
    assert result["contrasts"] == permuted["contrasts"]
    table = result["metrics"]
    assert table.cell.tolist() == ["M00", "M10", "M01", "M11"]
    assert table.n_train.eq(120).all() and table.n_eval.eq(80).all()
    for column in ("train_membership_sha256", "eval_membership_sha256", "embedding_sha256"):
        assert table[column].nunique() == 1
    assert (table.n_features == table.n_embedding+table.n_manual+table.n_source).all()
    assert all(params == classifier_factory().get_params() for params in result["heads"].values())
    if scenario == "redundant_signal":
        np.testing.assert_allclose(table.accuracy, [.5, 1, 1, 1])
        assert result["contrasts"]["interaction"] == pytest.approx(-.5)
        assert result["contrasts"]["naive_sum_of_gains"] != result["contrasts"]["joint_gain"]
    else:
        np.testing.assert_allclose(table.accuracy, [1, 1, 1, 1])
        assert result["contrasts"]["interaction"] == pytest.approx(0)


def test_production_overlap_guards_reused():
    train, evaluation, embeddings = make_fixture("redundant_signal")
    evaluation.loc[0, "question"] = train.loc[0, "question"]
    with pytest.raises(ValueError, match="content overlap"):
        run_scenario("redundant_signal", train, evaluation, embeddings)


def test_notebook_contract():
    notebook = json.loads(Path("notebooks/feature_group_interaction_offline.ipynb").read_text())
    code = "\n".join("".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code")
    assert "run_experiment" in code
    assert "feature_group_interaction_view" in code
    assert "fit(" not in code


ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/feature_group_interaction_offline.ipynb"
TABLE_MIME = "application/vnd.ap594.table+json"

# Runs inside the child kernel, not pytest's process. Capture only objects passed
# to display, while preserving their ordinary HTML/text output for inspection.
KERNEL_SETUP = r'''
import socket
def _ap594_denied(*args, **kwargs):
    raise AssertionError("AP594 forbids outbound network")
socket.socket.connect = _ap594_denied
socket.socket.connect_ex = _ap594_denied
socket.create_connection = _ap594_denied
socket.getaddrinfo = _ap594_denied
for _connect in (socket.create_connection, socket.socket().connect,
                 socket.socket().connect_ex, socket.getaddrinfo):
    try:
        _connect("192.0.2.1", 443)
    except AssertionError:
        pass
    else:
        raise AssertionError("network guard ineffective")
import json
import pandas as pd
import IPython.display as _display_module
from sklearn.linear_model import LogisticRegression
_ap594_fit_calls = []
_ap594_original_fit = LogisticRegression.fit
def _ap594_fit(self, *args, **kwargs):
    _ap594_fit_calls.append(1)
    return _ap594_original_fit(self, *args, **kwargs)
LogisticRegression.fit = _ap594_fit
_ap594_original_display = _display_module.display
def _ap594_display(*objects, **kwargs):
    _ap594_original_display(*objects, **kwargs)
    for obj in objects:
        if isinstance(obj, pd.DataFrame):
            payload = json.loads(obj.to_json(orient="split"))
            _ap594_original_display(
                {"application/vnd.ap594.table+json": payload}, raw=True)
_display_module.display = _ap594_display
'''


def _execute_presentation(mutation=None):
    before = NOTEBOOK.read_bytes()
    notebook = nbformat.reads(before.decode(), as_version=4)
    # Never trust committed/stale outputs as evidence of this execution.
    for cell in notebook.cells:
        if cell.cell_type == "code":
            cell.outputs = []
            cell.execution_count = None
            if "results = run_experiment()" in cell.source:
                cell.source += "\n_ap594_fits_at_render = len(_ap594_fit_calls)"
            if mutation == "swap_labels" and "display(metrics[[" in cell.source:
                cell.source = cell.source.replace(
                    "'n_features','seed']])",
                    "'n_features','seed']].rename(columns={'manual':'source','source':'manual'}))")
            if mutation == "wrong_contrast" and "display(contrasts)" in cell.source:
                cell.source = cell.source.replace(
                    "display(contrasts)", "display(contrasts.assign(interaction=0.125))")
    notebook.cells.insert(0, nbformat.v4.new_code_cell(KERNEL_SETUP))
    notebook.cells.append(nbformat.v4.new_code_cell(
        "assert len(_ap594_fit_calls) == _ap594_fits_at_render > 0\n"
        "print('AP594 fits before/after render:', _ap594_fits_at_render, len(_ap594_fit_calls))"))
    executed = NotebookClient(
        notebook, timeout=120, kernel_name="python3",
        resources={"metadata": {"path": str(ROOT)}},
    ).execute()
    assert NOTEBOOK.read_bytes() == before, "Run All must not write the notebook"
    code = [c for c in executed.cells if c.cell_type == "code"]
    assert [c.execution_count for c in code] == list(range(1, len(code) + 1))
    outputs = [out for cell in code for out in cell.outputs]
    assert not any(out.output_type == "error" for out in outputs)
    assert sum("text/html" in out.get("data", {}) for out in outputs) == 4
    tables = [out.data[TABLE_MIME] for out in outputs if TABLE_MIME in out.get("data", {})]
    assert len(tables) == 4, "metrics, membership, pivot and contrasts must be displayed"
    return executed, tables


def _assert_displayed_tables(tables):
    metrics, membership, pivot, contrasts = [
        pd.DataFrame(t["data"], columns=t["columns"], index=t["index"])
        if not isinstance(t["index"][0], list) else
        pd.DataFrame(t["data"], columns=t["columns"],
                     index=pd.MultiIndex.from_tuples(map(tuple, t["index"])))
        for t in tables
    ]
    scenarios = {"redundant_signal", "embedding_sufficient"}
    assert len(metrics) == 8 and set(metrics.scenario) == scenarios
    assert len(membership) == 2 and set(membership.scenario) == scenarios
    assert list(pivot.columns) == ["source absent", "source present"]
    assert set(pivot.index) == {(s, m) for s in scenarios for m in (0, 1)}
    assert set(contrasts.index) == scenarios
    assert metrics.n_train.eq(120).all() and metrics.n_eval.eq(80).all()
    assert metrics.n_embedding.eq(1).all() and metrics.seed.eq(469).all()
    assert metrics.n_features.eq(metrics.n_embedding + metrics.n_manual + metrics.n_source).all()
    for scenario in scenarios:
        rows = metrics[metrics.scenario == scenario].set_index("cell")
        assert list(rows.index) == ["M00", "M10", "M01", "M11"]
        for cell, row in rows.iterrows():
            assert (row.manual, row.source) == (int(cell[1]), int(cell[2]))
            assert (row.n_manual > 0) == bool(row.manual)
            assert (row.n_source > 0) == bool(row.source)
            column = "source present" if row.source else "source absent"
            assert pivot.loc[(scenario, row.manual), column] == row.accuracy
        # Independent provenance oracle from the fixture, not result['metrics'].
        train, evaluation, embeddings = make_fixture(scenario)
        import hashlib
        def digest(value):
            return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                            separators=(",", ":")).encode()).hexdigest()
        expected = {
            "train_membership_sha256": digest(sorted(train.id.tolist())),
            "eval_membership_sha256": digest(sorted(evaluation.id.tolist())),
            "embedding_sha256": digest({k: np.asarray(v).tolist() for k, v in embeddings.items()}),
        }
        member = membership.set_index("scenario").loc[scenario]
        for key, value in expected.items():
            assert member[key] == value
        m00, m10, m01, m11 = rows.loc[["M00", "M10", "M01", "M11"], "accuracy"]
        np.testing.assert_allclose([m00, m10, m01, m11],
                                   [.5, 1, 1, 1] if scenario == "redundant_signal" else [1]*4)
        # Deliberately do not call interaction_contrasts: displayed accuracy is
        # the oracle and a presentation-only corruption must fail this check.
        expected_contrasts = {
            "manual_without_source": m10-m00, "manual_with_source": m11-m01,
            "source_without_manual": m01-m00, "source_with_manual": m11-m10,
            "interaction": m11-m10-m01+m00,
            "joint_gain": m11-m00, "naive_sum_of_gains": m10+m01-2*m00,
        }
        assert set(contrasts.columns) == set(expected_contrasts)
        for key, value in expected_contrasts.items():
            assert contrasts.loc[scenario, key] == pytest.approx(value)
        assert contrasts.loc[scenario, "interaction"] == (-.5 if scenario == "redundant_signal" else 0)
    assert contrasts.loc["redundant_signal", "joint_gain"] == .5
    assert contrasts.loc["redundant_signal", "naive_sum_of_gains"] == 1


@pytest.fixture(scope="module")
def executed_presentation():
    return _execute_presentation()


def test_fresh_kernel_displayed_factorial(executed_presentation):
    _, tables = executed_presentation
    _assert_displayed_tables(tables)


@pytest.mark.parametrize("mutation", ["swap_labels", "wrong_contrast"])
def test_presentation_only_negative_controls(mutation):
    # Execute modified copies only; helper tests and the on-disk notebook stay
    # untouched. Notebook's own helper-based assertions still succeed.
    _, tables = _execute_presentation(mutation)
    with pytest.raises(AssertionError):
        _assert_displayed_tables(tables)


@pytest.mark.parametrize("table_index", range(4))
def test_missing_display_is_detected(executed_presentation, table_index):
    _, original = executed_presentation
    tables = deepcopy(original)
    tables[table_index]["data"] = tables[table_index]["data"][:-1]
    tables[table_index]["index"] = tables[table_index]["index"][:-1]
    with pytest.raises(AssertionError):
        _assert_displayed_tables(tables)
