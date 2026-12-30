import numpy as np
import pandas as pd
import pytest

from scripts import val_loso_ablation as m


@pytest.fixture
def inputs():
    def panel(split):
        return pd.DataFrame([
            dict(id=f'{split}-{s}-{i}', group_id=f'{split}-{s}-{i//2}', source=s,
                 split=split, status='assigned', correct_local=bool(i % 2))
            for s in m.cv.SOURCES for i in range(6)])

    train, val = panel('train'), panel('val')
    ids = train.id.tolist() + val.id.tolist()
    x = np.random.default_rng(5).normal(size=(len(ids), 5))
    return train, val, val.iloc[:0], train.copy(), ids, x, {}


def test_source_and_group_exclusion_before_fit(inputs, monkeypatch):
    train, val, _, registry, *_ = inputs
    registry.loc[6, 'group_id'] = train.loc[6, 'group_id'] = train.loc[0, 'group_id']
    registry.loc[len(registry)] = dict(registry.iloc[0], id='unlabeled', group_id=train.loc[8, 'group_id'])
    original = m.cv.fit_predict
    calls = []

    def guarded(x, y, fit, target):
        assert max(fit) < len(train) <= min(target)
        cohort = val.iloc[target - len(train)]
        if calls:
            held = m.cv.SOURCES[len(calls) - 1]
            assert set(cohort.source) == {held}
            assert set(train.iloc[fit].source) == set(m.cv.SOURCES) - {held}
            assert not set(train.iloc[fit].group_id) & set(registry[registry.source == held].group_id)
        else:
            assert len(fit) == len(train) and len(cohort) == len(val)
        calls.append(len(fit))
        return original(x, y, fit, target)

    monkeypatch.setattr(m.cv, 'fit_predict', guarded)
    result, preds = m.evaluate(*inputs, repeats=5)
    # Row 6 plus both members of the second group (rows 8 and 9).
    assert len(calls) == 5 and result['sources'][0]['purged']['rows'] == 3
    assert result['sources'][0]['purged']['groups'] == 2
    assert len(preds) == len(val) and {p['id'] for p in preds} == set(val.id)


@pytest.mark.parametrize('problem', ['group', 'source', 'split', 'duplicate', 'missing', 'wrong_id'])
def test_reject_leakage_and_bad_mapping(inputs, problem):
    train, val, _, _, ids, *_ = inputs
    if problem == 'group':
        val.loc[0, 'group_id'] = train.loc[0, 'group_id']
    elif problem == 'source':
        train.loc[0, 'source'] = m.cv.SOURCES[1]
    elif problem == 'split':
        val.loc[0, 'split'] = 'test'
    elif problem == 'duplicate':
        ids[-1] = ids[0]
    elif problem == 'missing':
        ids[-1] = 'other'
    else:
        val.loc[0, 'id'] = train.loc[0, 'id']
    with pytest.raises(ValueError):
        m.evaluate(*inputs, repeats=3)


def test_single_class_is_unavailable(inputs):
    train, val = inputs[:2]
    val.loc[val.source == m.cv.SOURCES[0], 'correct_local'] = True
    train.loc[train.source != m.cv.SOURCES[1], 'correct_local'] = False
    result, _ = m.evaluate(*inputs, repeats=5)
    first, second = result['sources'][:2]
    for key in ['full_auc', 'loso_auc', 'delta_loso_minus_full']:
        assert first[key]['value'] is first[key]['ci95'] is None
        assert first[key]['reason'] == 'single_class_validation'
    assert second['loso_auc']['reason'] == 'single_class_loso_train'
    assert second['delta_loso_minus_full']['value'] is None
    assert second['full_auc']['value'] is not None


def test_reproducible_id_join_and_paired_ci(inputs):
    *frames, ids, x, hashes = inputs
    assert m.evaluate(*inputs, repeats=10) == m.evaluate(*frames, ids[::-1], x[::-1], hashes, repeats=10)
    y = np.tile([0, 1], 4)
    scores = np.arange(8)
    result = m.metric(y, np.repeat(np.arange(4), 2), scores, 20, other=scores)
    assert result['ci95'] == [0, 0] and result['valid_bootstraps'] == 20


@pytest.mark.skipif(not all(p.exists() for p in (m.cv.LABELS, m.cv.EMBEDDINGS, m.panel.EXPORT,
                                                 m.panel.PLAN, m.panel.DATASET)), reason='Local snapshot absent')
def test_pinned_integration():
    inputs = m.load_inputs()
    result, predictions = m.evaluate(*inputs, repeats=5)
    assert result['full_train']['rows'] == 724
    assert result['excluded']['rows'] == 18
    assert len(predictions) == len({p['id'] for p in predictions}) == 475
    assert {p['id'] for p in predictions} == set(inputs[1].id)
    assert [r['val']['rows'] for r in result['sources']] == [131, 165, 148, 31]
    assert all(r['delta_loso_minus_full']['value'] is not None for r in result['sources'])
