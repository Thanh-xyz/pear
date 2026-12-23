import importlib.util
from pathlib import Path

import numpy as np
import pytest

SPEC = importlib.util.spec_from_file_location("train_cv_loso", Path(__file__).resolve().parents[1] / "scripts/train_cv_loso.py")
m = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(m)


def fixture_data():
    rows = [{"id": f"{s}-{i}", "group_id": f"g-{s}-{i//2}", "source": s,
             "correct_local": bool(i % 2)} for s in m.SOURCES for i in range(12)]
    ids = [r["id"] for r in rows]
    x = np.random.default_rng(1).normal(size=(len(rows), 4))
    return rows, ids, x


def test_alignment_is_id_based():
    rows, ids, x = fixture_data()
    frame, aligned = m.align_inputs(rows, ids[::-1], x[::-1])
    np.testing.assert_array_equal(aligned, x)
    assert len(frame) == 48


@pytest.mark.parametrize("kind", ["duplicate", "missing", "bad_label", "missing_group", "nonfinite"])
def test_reject_bad_inputs(kind):
    rows, ids, x = fixture_data()
    if kind == "duplicate": rows[1]["id"] = rows[0]["id"]
    if kind == "missing": ids[0] = "absent"
    if kind == "bad_label": rows[0]["correct_local"] = None
    if kind == "missing_group": rows[0]["group_id"] = None
    if kind == "nonfinite": x[0, 0] = np.nan
    with pytest.raises(ValueError): m.align_inputs(rows, ids, x)


def test_group_folds_no_overlap_and_deterministic():
    groups = np.repeat(np.arange(20), 3)
    folds = m.group_folds(groups)
    for (a, b), (c, d) in zip(folds, m.group_folds(groups)):
        assert not set(groups[a]) & set(groups[b])
        np.testing.assert_array_equal(b, d)
    assert sorted(np.concatenate([b for a, b in folds])) == list(range(60))


def test_single_class_is_unknown_not_half():
    assert m.auc(np.ones(4), np.arange(4)) is None
    assert m.interval(np.ones(4), np.arange(4), np.arange(4), repeats=10)["ci95"] is None
    with pytest.raises(ValueError): m.fit_predict(np.ones((4, 2)), np.ones(4), np.array([0, 1]), np.array([2, 3]))


def test_evaluate_purges_cross_source_groups(monkeypatch):
    rows, ids, x = fixture_data()
    rows[12]["group_id"] = rows[0]["group_id"]
    frame, x = m.align_inputs(rows, ids, x)
    original = m.fit_predict
    def checked(x, y, train, test):
        assert not set(frame.iloc[train].group_id) & set(frame.iloc[test].group_id)
        return original(x, y, train, test)
    monkeypatch.setattr(m, "fit_predict", checked)
    result = m.evaluate(frame, x, repeats=10)
    assert len(result["predictions"]) == 48
    assert len(result["sources"]) == 4
    assert result["sources"][0]["cross_source_group_rows_purged"] == 1
    assert all(0 <= p["p_correct_local_loso"] <= 1 for p in result["predictions"])


def test_paired_identical_scores_have_zero_delta_ci():
    y = np.tile([0, 1], 10)
    scores = np.arange(20) / 20
    assert m.interval(y, scores, np.arange(20), other=scores, repeats=30)["ci95"] == [0., 0.]
