"""AP587: reconcile the four actual displays, including independent ID accounting."""
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import numpy as np
import pandas as pd
import pytest

from examples import router_auc_policy_scale_offline as replay

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "notebooks/router_auc_policy_scale_offline.ipynb"
MIME = "application/vnd.ap587+json"
POLICY_COLUMNS = ["transform", "mode", "threshold", "scope_rows", "accuracy",
                  "cost_usd", "changed_ids", "tier0_calls", "tier1_calls", "tier2_calls"]
WITNESS_COLUMNS = ["id", "transform", "mode", "threshold", "score_local", "score_flash",
                   "score_pro", "eligible_count", "baseline_tier", "tier", "correct",
                   "cost_usd", "review_status"]

# Execute before notebook cells in the child kernel (pytest's socket is unrelated).
# Capture all rows/columns of each display argument before pandas formatting.
BOOTSTRAP = '''
import socket
def _ap587_no_network(*args, **kwargs):
    raise RuntimeError("AP587 network forbidden")
socket.create_connection = _ap587_no_network
socket.socket.connect = _ap587_no_network
socket.socket.connect_ex = _ap587_no_network
for _ap587_attempt in (
    lambda: socket.create_connection(("192.0.2.1", 443)),
    lambda: socket.socket().connect(("192.0.2.1", 443)),
    lambda: socket.socket().connect_ex(("192.0.2.1", 443)),
):
    try:
        _ap587_attempt()
    except RuntimeError as exc:
        assert str(exc) == "AP587 network forbidden"
    else:
        raise AssertionError("network guard missing")
import IPython.display as _ap587_display_module
import pandas as _ap587_pd
_ap587_original_display = _ap587_display_module.display
def _ap587_display(*objects, **kwargs):
    for obj in objects:
        if isinstance(obj, _ap587_pd.DataFrame):
            _ap587_original_display({"application/vnd.ap587+json": {
                "kind": "DataFrame",
                "split": obj.to_json(orient="split", double_precision=15)
            }}, raw=True)
    return _ap587_original_display(*objects, **kwargs)
_ap587_display_module.display = _ap587_display
'''


@pytest.fixture(scope="module")
def executed_outputs():
    original = NOTEBOOK.read_bytes()
    nb = nbformat.reads(original.decode(), as_version=4)
    for cell in nb.cells:
        if cell.cell_type == "code":
            cell.outputs, cell.execution_count = [], None
    nb.cells.insert(0, nbformat.v4.new_code_cell(BOOTSTRAP))
    nb.cells.append(nbformat.v4.new_code_cell('''
assert not filter_witnesses(witnesses, id='missing').shape[0]
_ap587_original_display({"application/vnd.ap587+json": {
    "kind": "snapshot", "seed": result['seed'],
    "fixture_sha256": result['fixture_sha256'],
    **{name: result[name].to_json(orient="split", double_precision=15)
       for name in ('ranking', 'policy', 'witnesses')}
}}, raw=True)
'''))
    try:
        executed = NotebookClient(nb, timeout=120, kernel_name="python3",
                                 resources={"metadata": {"path": str(ROOT)}}).execute()
    finally:
        assert NOTEBOOK.read_bytes() == original, "Run All must preserve notebook bytes"
    codes = [c for c in executed.cells if c.cell_type == "code"]
    assert all(c.execution_count is not None for c in codes)
    outputs = [o for c in codes for o in c.outputs]
    assert not any(o.output_type == "error" for o in outputs)
    html = [o.data["text/html"] for o in outputs if "text/html" in o.get("data", {})]
    assert len(html) == 4
    assert any("not_reviewed" in text for text in html)
    assert any("cost_usd" in text for text in html)
    return outputs


def _frame(split):
    return pd.read_json(StringIO(split), orient="split", precise_float=True)


def _equal(actual, expected):
    pd.testing.assert_frame_equal(actual, expected, check_dtype=False,
                                  check_exact=False, rtol=1e-12, atol=1e-14)


def _captured(outputs):
    return [out["data"][MIME] for out in outputs if MIME in out.get("data", {})]


def _reconcile(outputs):
    captures = _captured(outputs)
    assert [c["kind"] for c in captures] == ["DataFrame"] * 4 + ["snapshot"]
    shown_ranking, shown_policy, shown_changed, shown_fallback = (
        _frame(c["split"]) for c in captures[:4])
    snapshot = captures[-1]
    expected = replay.run_experiment()
    assert snapshot["seed"] == expected["seed"] == 508
    assert snapshot["fixture_sha256"] == expected["fixture_sha256"] == replay.fixture_hash()
    ranking, policy, witnesses = (_frame(snapshot[k]) for k in ("ranking", "policy", "witnesses"))
    for name, frame in zip(("ranking", "policy", "witnesses"), (ranking, policy, witnesses)):
        _equal(frame, expected[name])
    assert (len(ranking), len(policy), len(witnesses)) == (12, 8, 64)
    assert ranking.columns.tolist() == ["transform", "tier", "n", "positive_n", "auc", "brier"]
    _equal(shown_ranking, ranking)
    _equal(shown_policy, policy[POLICY_COLUMNS])
    changed = witnesses.loc[witnesses["mode"].eq("fixed") & witnesses.changed]
    fallback = witnesses.loc[witnesses["mode"].eq("transported") & witnesses.id.eq("scale-03")]
    _equal(shown_changed, changed[WITNESS_COLUMNS].head(12))
    _equal(shown_fallback, fallback[WITNESS_COLUMNS])
    assert not changed.empty and len(fallback) == 4
    assert witnesses.review_status.eq("not_reviewed").all()

    # Independent fixture-level oracle: no router/simulator/helper rerun can
    # hide a shared bug in ID alignment, eligibility, selected outcome or USD.
    tiers = ["local", "flash", "pro"]
    ids = [f"scale-{i:02}" for i in range(8)]
    costs = np.array([.001, .01, .1])
    correctness = np.asarray(replay.CORRECT)
    base = np.asarray(replay.SCORES)
    baseline = np.array([0, 1, 2, 2, 0, 0, 1, 0])
    transforms = {"identity": lambda x: x, "square": lambda x: x ** 2,
                  "sqrt": np.sqrt, "affine": lambda x: .1 + .8 * x}
    for name, transform in transforms.items():
        scores = transform(base)
        assert np.all(np.diff(transform(np.linspace(0, 1, 1001))) > 0)
        for j, tier in enumerate(tiers):
            r = shown_ranking.loc[shown_ranking["transform"].eq(name) & shown_ranking.tier.eq(tier)]
            assert len(r) == 1
            positives = scores[correctness[:, j], j]
            negatives = scores[~correctness[:, j], j]
            auc = (positives[:, None] > negatives).mean()
            assert r.iloc[0]["n"] == 8 and r.iloc[0].positive_n == len(positives)
            assert r.iloc[0].auc == pytest.approx(auc, abs=replay.AUC_ATOL)
            assert r.iloc[0].brier == pytest.approx(((scores[:, j] - correctness[:, j]) ** 2).mean())
            identity_auc = shown_ranking.loc[shown_ranking["transform"].eq("identity") & shown_ranking.tier.eq(tier), "auc"].iloc[0]
            assert r.iloc[0].auc == pytest.approx(identity_auc, abs=replay.AUC_ATOL)
            np.testing.assert_array_equal(np.argsort(scores[:, j]), np.argsort(base[:, j]))
        for mode in ("fixed", "transported"):
            threshold = .6 if mode == "fixed" else float(transform(.6))
            part = witnesses.loc[witnesses["transform"].eq(name) & witnesses["mode"].eq(mode)]
            assert part.id.tolist() == ids
            assert not part.id.duplicated().any()
            np.testing.assert_allclose(part[[f"score_{t}" for t in tiers]], scores, rtol=0, atol=1e-14)
            np.testing.assert_allclose(part.threshold, threshold, rtol=0, atol=1e-14)
            eligible = scores >= threshold
            selected = np.array([np.flatnonzero(row)[0] if row.any() else 2 for row in eligible])
            np.testing.assert_array_equal(part.eligible_count, eligible.sum(axis=1))
            np.testing.assert_array_equal(part.tier_index, selected)
            assert part.tier.tolist() == [tiers[j] for j in selected]
            np.testing.assert_array_equal(part.baseline_tier, baseline)
            np.testing.assert_array_equal(part.changed, selected != baseline)
            np.testing.assert_array_equal(part.correct, correctness[np.arange(8), selected])
            np.testing.assert_allclose(part.cost_usd, costs[selected], rtol=0, atol=1e-14)
            p = shown_policy.loc[shown_policy["transform"].eq(name) & shown_policy["mode"].eq(mode)]
            assert len(p) == 1
            p = p.iloc[0]
            assert p.threshold == pytest.approx(threshold, abs=1e-14)
            assert p.scope_rows == len(part) == 8
            assert p.accuracy == pytest.approx(part.correct.sum() / len(part))
            assert p.cost_usd == pytest.approx(part.cost_usd.sum(), abs=1e-14)
            assert p.changed_ids == int(part.changed.sum())
            for j, tier in enumerate(tiers):
                assert p[f"tier{j}_calls"] == int(part.tier.eq(tier).sum())
            if mode == "transported":
                assert part.set_index("id").tier.to_dict() == dict(zip(ids, [tiers[j] for j in baseline]))
                assert p.changed_ids == 0
    assert fallback.eligible_count.eq(0).all()
    assert fallback.tier_index.eq(2).all() and shown_fallback.tier.eq("pro").all()


def test_clean_kernel_outputs_and_shared_logic(executed_outputs):
    _reconcile(executed_outputs)


@pytest.mark.parametrize("table,field,value", [
    (0, "auc", .123), (1, "cost_usd", 123.), (1, "tier0_calls", 99),
    (2, "cost_usd", 123.), (2, "tier", "wrong-tier"),
    (3, "cost_usd", 123.), (3, "tier", "local"),
])
def test_display_mutation_cannot_hide_behind_result_or_html(executed_outputs, table, field, value):
    outputs = deepcopy(executed_outputs)
    captures = _captured(outputs)
    split = json.loads(captures[table]["split"])
    split["data"][0][split["columns"].index(field)] = value
    captures[table]["split"] = json.dumps(split)
    assert captures[-1] == _captured(executed_outputs)[-1], "result was not mutated"
    assert [o.get("data", {}).get("text/html") for o in outputs] == [
        o.get("data", {}).get("text/html") for o in executed_outputs]
    with pytest.raises(AssertionError):
        _reconcile(outputs)
