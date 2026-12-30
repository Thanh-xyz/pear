"""Offline diagnostics for validation calibration; no API or test evaluation."""
import numpy as np
import pandas as pd
import pytest

from scripts import val_local_calibration as cal


def test_group_isolation_and_own_fold_label_invariance():
    groups = np.repeat(np.arange(24), 2)
    y = np.tile([0, 1], 24)
    p = np.random.default_rng(7).uniform(.05, .95, len(y))
    out, folds, audit = cal.cross_fit(p, y, groups, folds=4)
    np.testing.assert_array_equal(out['raw'], p)
    for row in audit:
        held = folds == row['fold']
        assert not set(groups[held]) & set(groups[~held])
        assert row['score']['n'] == held.sum() == 12
        assert row['fit']['n'] == 36
        flipped = y.copy()
        flipped[held] = 1 - flipped[held]
        other, other_folds, _ = cal.cross_fit(p, flipped, groups, folds=4)
        np.testing.assert_array_equal(other_folds, folds)
        for m in cal.METHODS:
            np.testing.assert_allclose(out[m][held], other[m][held])


def test_reject_bad_split_and_train_val_leakage():
    train = pd.DataFrame(dict(id=['a'], split=['train'], group_id=['x'], correct_local=[True]))
    val = train.assign(id='b', split='val', group_id='y', status='assigned')
    excluded = val.assign(id='c', group_id='z', status='incomplete', correct_local=None)
    cal.check_panels(train, val, excluded)
    with pytest.raises(ValueError, match='group overlap'):
        cal.check_panels(train, val.assign(group_id='x'), excluded)
    with pytest.raises(ValueError, match='group overlap'):
        cal.check_panels(train, val, excluded.assign(group_id='x'))
    with pytest.raises(ValueError, match='overlapping ID'):
        cal.check_panels(train, val.assign(id='a'), excluded)
    with pytest.raises(ValueError, match='validation'):
        cal.check_panels(train, val.assign(split='test'), excluded)
    with pytest.raises(ValueError, match='observed'):
        cal.check_panels(train, val.assign(correct_local=None), excluded)


def test_embedding_id_lookup_and_fail_closed():
    matrix = np.array([[3.], [1.], [np.nan]])
    ids = ['c', 'a', 'b']
    np.testing.assert_array_equal(cal.align_embeddings(matrix, ids, ['a', 'c']), [[1.], [3.]])
    for bad in (['c', 'c', 'b'], ['a', 'b'], ['d', 'a', 'b']):
        with pytest.raises(ValueError, match='ID'):
            cal.align_embeddings(matrix, bad, ['c'])
    with pytest.raises(ValueError, match='Non-finite'):
        cal.align_embeddings(matrix, ids, ['b'])


@pytest.mark.parametrize('bad', [np.nan, np.inf, -np.inf, -.01, 1.01])
def test_bad_probabilities(bad):
    with pytest.raises(ValueError, match='finite'):
        cal.cross_fit([bad, 1.], [0, 1], [0, 1], folds=2)
    with pytest.raises(ValueError, match='finite'):
        cal.metrics([0, 1], [bad, 1.], 2)


def test_single_class_fold_rejected_without_fallback():
    with pytest.raises(ValueError, match='one class'):
        cal.cross_fit([.1, .2, .3, .4], [0, 0, 1, 1], [0, 0, 1, 1], folds=2)


def test_hand_metrics_empty_bin_and_boundaries():
    # One positive outranks both negatives and one outranks only the first.
    scores, rows = cal.metrics([0, 1, 0, 1], [0., .25, .75, 1.], 5, bins=4)
    assert scores == pytest.approx(dict(brier=1.125 / 4, ece=1.5 / 4, auc=.75,
                                        n=4, n_val=5, coverage=.8, assigned_coverage=1.))
    assert [b['n'] for b in rows] == [1, 1, 0, 2]
    assert rows[2]['mean_probability'] is rows[2]['fraction_correct'] is None


def test_real_panel_and_train_only_fit(monkeypatch):
    if not all(p.exists() for p in (cal.cv.LABELS, cal.cv.EMBEDDINGS, cal.panel.EXPORT,
                                    cal.panel.DATASET, cal.panel.PLAN)):
        pytest.skip('Local pinned data unavailable')
    original = cal.cv.router_scores
    train, x, _ = cal.cv.load_inputs()
    calls = []

    def spy(x_train, y_train, x_val, seed):
        np.testing.assert_array_equal(x_train, x)
        np.testing.assert_array_equal(y_train, train.correct_local)
        assert x_val.shape == (475, 1024)
        calls.append(seed)
        return original(x_train, y_train, x_val, seed)

    monkeypatch.setattr(cal.cv, 'router_scores', spy)
    summary, bins, oof, excluded = cal.evaluate()
    assert calls == [42]
    assert summary['panels']['train']['sorted_ids_sha256'] == (
        '333d0232b3b4321a191ac31eaf353ed8f2a209c767b69ce833fd0398b53a5e32')
    assert cal.id_hash(oof.id) == '224f531f1de0e5a5573b51c9d2a8ee7f0c0501e79393468fc9a4d61df118bd3c'
    assert len(excluded) == 18 and set(excluded.id).isdisjoint(oof.id)
    assert oof.correct_local.sum() == 219 and oof.id.nunique() == 475
    assert oof.groupby('group_id').fold.nunique().eq(1).all()
    assert oof.fold.value_counts().tolist() == [95] * 5
    assert bins.groupby('method').n.sum().to_dict() == dict.fromkeys(cal.METHODS, 475)
    for method in cal.METHODS:
        assert oof[method].between(0, 1).all()
        assert summary['metrics'][method]['coverage'] == 475 / 493
