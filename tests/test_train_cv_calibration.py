"""Synthetic-only tests: no val/test labels or network access."""
import numpy as np
import pytest

from scripts import train_cv_calibration as calibration


def fixture_data():
    rng = np.random.default_rng(7)
    groups = np.repeat(np.arange(36), 2)
    x = rng.normal(size=(72, 6))
    y = np.tile([0, 1], 36)
    return x, y, groups


def test_nested_group_isolation_and_coverage():
    x, y, groups = fixture_data()
    result = calibration.cross_fit(x, y, groups, folds=3, inner_folds=3)
    evaluations = []
    for fold in result['split_audit']:
        train, test = fold['router_fit_and_calibrator_indices'], fold['evaluation_indices']
        evaluations.extend(test)
        assert set(groups[train]).isdisjoint(groups[test])
        scored = []
        for inner in fold['inner']:
            fit, score = inner['fit_indices'], inner['score_indices']
            assert set(groups[fit]).isdisjoint(groups[score])
            assert set(fit + score) == set(train)
            assert set(fit + score).isdisjoint(test)
            scored.extend(score)
        assert sorted(scored) == sorted(train)
    assert sorted(evaluations) == list(range(len(y)))
    for probabilities in result['probabilities'].values():
        assert np.isfinite(probabilities).all()
        assert np.all((np.array(probabilities) >= 0) & (np.array(probabilities) <= 1))


def test_evaluation_labels_do_not_affect_own_fold_predictions():
    x, y, groups = fixture_data()
    first = calibration.cross_fit(x, y, groups, folds=3, inner_folds=3)
    heldout = first['split_audit'][0]['evaluation_indices']
    changed_y = y.copy()
    changed_y[heldout] = 1 - changed_y[heldout]
    second = calibration.cross_fit(x, changed_y, groups, folds=3, inner_folds=3)
    for method in first['probabilities']:
        np.testing.assert_array_equal(np.array(first['probabilities'][method])[heldout],
                                      np.array(second['probabilities'][method])[heldout])


def test_reproducible():
    args = fixture_data()
    assert calibration.cross_fit(*args, folds=3, inner_folds=3) == calibration.cross_fit(
        *args, folds=3, inner_folds=3)


def test_metrics_edges():
    perfect = calibration.reliability([0, 1], [0., 1.])
    assert perfect['ece'] == perfect['brier'] == 0
    assert perfect['bins'][0]['n'] == perfect['bins'][-1]['n'] == 1
    wrong = calibration.reliability([0, 1], [1., 0.])
    assert wrong['ece'] == wrong['brier'] == 1
    with pytest.raises(ValueError):
        calibration.reliability([0], [float('nan')])


def test_degenerate_folds_fail_without_silent_wrong_label():
    with pytest.raises(ValueError, match='distinct groups'):
        calibration.grouped_splits([0, 0], 2, 42)
    x, y, groups = fixture_data()
    with pytest.raises(ValueError, match='one class'):
        calibration.cross_fit(x, np.zeros_like(y), groups, folds=3, inner_folds=3)


def test_loader_is_fixed_to_approved_input():
    assert calibration.LABELS.name == 'train_labels_diagnostic.jsonl'
    assert calibration.LABELS.parent.name == 'kaggle-bundle-v2'
    assert calibration.EMBEDDINGS.name == 'bge-m3'
    assert calibration.ARTIFACT.name == 'AP8004'
