import json

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from examples.isotonic_ranking_ties_offline import (
    compare_scores, export_control, make_fixtures, pair_auc, run_control,
)


def rank_auc(labels, scores):
    """Independent rank-sum formulation (no positive-negative pair loop)."""
    labels = np.asarray(labels)
    n_pos, n_neg = int(sum(labels)), len(labels) - int(sum(labels))
    if not n_pos or not n_neg:
        return None
    ranks = pd.Series(scores).rank(method="average").to_numpy()
    return (sum(ranks[labels == 1]) - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


def test_real_calibrator_tie_witness():
    result = run_control()
    strict, iso = result["summary"]
    assert result["manifest"]["calibrator"]["fallback"] is None
    assert result["manifest"]["calibrator"]["n_valid"] == 8
    assert strict["new_ties_all_pairs"] == strict["order_inversions"] == 0
    assert strict["auc_before"] == strict["auc_after"] == .75
    assert iso["order_inversions"] == 0
    assert iso["new_ties_all_pairs"] == 6
    assert iso["new_ties_positive_negative"] == 4
    assert iso["auc_after"] == .5
    assert iso["auc_delta"] == -.25
    table = pd.DataFrame(result["scores"])
    for key in ("score_before", "strict_affine", "isotonic"):
        assert pair_auc(table.label, table[key]) == rank_auc(table.label, table[key])
        assert pair_auc(table.label, table[key]) == roc_auc_score(table.label, table[key])
    assert (np.diff(table.strict_affine) > 0).all()
    assert (table.isotonic == .5).all()
    assert all(row["data_kind"] == "synthetic" for row in result["scores"] + result["summary"])


def test_permutations_and_input_isolation():
    fit, evaluation = make_fixtures()
    original_fit, original_eval = fit.copy(deep=True), evaluation.copy(deep=True)
    baseline = run_control(fit, evaluation)
    for seed in (1, 8, 17):
        result = run_control(fit.sample(frac=1, random_state=seed),
                             evaluation.sample(frac=1, random_state=seed))
        assert result["summary"] == baseline["summary"]
        assert sorted(result["scores"], key=lambda r: r["id"]) == baseline["scores"]
    pd.testing.assert_frame_equal(fit, original_fit)
    pd.testing.assert_frame_equal(evaluation, original_eval)


@pytest.mark.parametrize("labels,scores", [([], []), ([0], [.2]),
                                           ([1, 1], [.3, .8]), ([0, 0], [.3, .8])])
def test_undefined_auc(labels, scores):
    assert pair_auc(labels, scores) is rank_auc(labels, scores) is None
    summary = compare_scores(labels, scores, scores)
    assert summary["auc_after"] is summary["auc_delta"] is None
    fit, evaluation = make_fixtures()
    evaluation = evaluation.iloc[:len(labels)].copy()
    evaluation["score"], evaluation["label"] = scores, labels
    assert all(row["auc_after"] is None for row in run_control(fit, evaluation)["summary"])


@pytest.mark.parametrize("column", ["id", "content"])
def test_overlap_rejected(column):
    fit, evaluation = make_fixtures()
    evaluation.loc[0, column] = fit.loc[0, column]
    with pytest.raises(ValueError, match="overlap"):
        run_control(fit, evaluation)


def test_export(tmp_path):
    result = export_control(tmp_path)
    assert json.loads((tmp_path / "results.json").read_text()) == result
    assert len(pd.read_csv(tmp_path / "scores.csv")) == 4
    assert len(pd.read_csv(tmp_path / "summary.csv")) == 2


@pytest.mark.parametrize("labels,scores", [([0], []), ([2], [.5]), ([0], [float("nan")])])
def test_invalid_metric_input(labels, scores):
    with pytest.raises(ValueError):
        pair_auc(labels, scores)
