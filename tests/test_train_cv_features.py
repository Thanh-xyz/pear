"""Synthetic-only tests: never open validation/test data or remote services."""
import numpy as np
import pandas as pd
import pytest

from scripts.train_cv_features import FEATURE_COLUMNS, evaluate, summarize
from sklearn.preprocessing import OneHotEncoder, StandardScaler


def synthetic():
    rng = np.random.default_rng(42)
    frame = pd.DataFrame([dict(id=str(i), group_id=str(i // 4),
                              question=f'Tính {i} + 1?', source=f's{i % 3}',
                              correct_local=bool(i % 2)) for i in range(60)])
    return frame, rng.normal(size=(60, 6))


def test_paired_group_folds_and_reproducibility():
    frame, embedding = synthetic()
    first = evaluate(frame, embedding)
    assert first == evaluate(frame, embedding)
    assert len(FEATURE_COLUMNS) == 22
    baseline = first['embedding']['folds']
    for result in first.values():
        assert result['valid_folds'] == 5
        assert 0 <= result['mean_auc'] <= 1
        assert [f['holdout_ids'] for f in result['folds']] == [f['holdout_ids'] for f in baseline]
        for fold in result['folds']:
            mask = frame.id.isin(fold['holdout_ids'])
            assert not set(frame[mask].group_id) & set(frame[~mask].group_id)
        assert sorted(i for f in result['folds'] for i in f['holdout_ids']) == sorted(frame.id)


def test_single_class_is_unavailable_not_zero():
    frame, embedding = synthetic()
    frame['correct_local'] = True
    for result in evaluate(frame, embedding).values():
        assert result['mean_auc'] is None
        assert result['ci95_unclipped'] is None
        assert all(f['auc'] is None for f in result['folds'])


def test_too_few_groups_and_summary():
    frame, embedding = synthetic()
    frame['group_id'] = 'one'
    with pytest.raises(ValueError, match='groups'):
        evaluate(frame, embedding)
    assert summarize([.4, .6])['mean_auc'] == .5
    assert summarize([None])['sd_auc'] is None


def test_preprocessors_fit_only_fold_train(monkeypatch):
    frame, embedding = synthetic()
    frame['source'] = frame.group_id  # every heldout source is unseen
    numeric_sizes, source_sizes = [], []
    original_numeric, original_source = StandardScaler.fit, OneHotEncoder.fit

    def numeric_fit(self, x, *args, **kwargs):
        numeric_sizes.append(len(x))
        return original_numeric(self, x, *args, **kwargs)

    def source_fit(self, x, *args, **kwargs):
        source_sizes.append(len(x))
        return original_source(self, x, *args, **kwargs)

    monkeypatch.setattr(StandardScaler, 'fit', numeric_fit)
    monkeypatch.setattr(OneHotEncoder, 'fit', source_fit)
    results = evaluate(frame, embedding)
    assert numeric_sizes == [48] * 15
    assert source_sizes == [48] * 5
    assert results['embedding_manual22_source']['valid_folds'] == 5
