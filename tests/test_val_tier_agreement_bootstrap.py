import numpy as np
import pandas as pd
import pytest

from scripts import val_tier_agreement_bootstrap as audit


def details():
    return pd.DataFrame([
        {'id': id_, 'group_id': group, 'router': router, 'source': 'math_vi',
         'label': label, 'choice': '0', 'error_type': error}
        for router in audit.profile.ROUTERS
        for id_, group, label, error in [('01', '001', '0', 'exact'), ('1', '001', '1', 'under'),
                                        ('02', '002', '3', 'all_wrong')]
    ])


def test_label_three_excluded_not_a_choice():
    rows = details()
    ids, matches = audit.agreement_panel(rows.sample(frac=1, random_state=1))
    assert len(ids) == 3 and matches.shape == (2, 5)
    assert matches.index.tolist() == ['001', '001']
    assert matches.sum().eq(1).all()
    rows.loc[rows.label.eq('3'), 'choice'] = '3'
    with pytest.raises(ValueError, match='Invalid label or choice'):
        audit.agreement_panel(rows)


def test_mismatched_id_even_on_excluded_row():
    rows = details()
    rows.loc[2, 'id'] = 'other'
    with pytest.raises(ValueError, match='five routers'):
        audit.agreement_panel(rows)


def test_duplicate_or_inconsistent_group_rejected():
    rows = details()
    with pytest.raises(ValueError, match='Duplicate'):
        audit.agreement_panel(pd.concat([rows, rows.iloc[:1]]))
    rows.loc[0, 'group_id'] = 'other'
    with pytest.raises(ValueError, match='metadata'):
        audit.agreement_panel(rows)


def test_whole_groups_shared_draws_and_variable_denominator():
    matches = pd.DataFrame({'a': [1, 1, 0], 'b': [0, 0, 1]},
                           index=pd.Index(['x', 'x', 'y'], name='group_id'))
    samples = audit.bootstrap_rates(matches, seed=9, replicates=1000)
    # xx, xy/yx and yy must yield 4, 3 and 2 IDs, respectively.
    assert set(map(tuple, samples.to_numpy())) == {(1, 0), (2/3, 1/3), (0, 1)}
    assert audit.pairwise(matches, replicates=1000).iloc[0].delta_a_minus_b == pytest.approx(1/3)


def test_identical_predictions_and_ten_pairs():
    _, matches = audit.agreement_panel(details())
    pairs = audit.pairwise(matches, replicates=1000)
    assert len(pairs) == 10
    assert pairs[['delta_a_minus_b', 'ci95_low', 'ci95_high']].eq(0).all().all()


def test_reversing_pair_negates_interval_and_preserves_seed():
    matches = pd.DataFrame({'a': [1, 1, 0, 1, 1], 'b': [0, 0, 1, 1, 0]},
                           index=pd.Index(list('abcde'), name='group_id'))
    ab = audit.pairwise(matches, replicates=1000).iloc[0]
    ba = audit.pairwise(matches.iloc[::-1, ::-1], replicates=1000).iloc[0]
    assert ab.delta_a_minus_b == -ba.delta_a_minus_b
    assert ab.ci95_low == pytest.approx(-ba.ci95_high)
    assert ab.ci95_high == pytest.approx(-ba.ci95_low)
    rng = np.random.default_rng(audit.SEED)
    draws = rng.integers(5, size=(1000, 5))
    delta = (matches.a - matches.b).to_numpy()[draws].mean(axis=1)
    np.testing.assert_allclose([ab.ci95_low, ab.ci95_high], np.percentile(delta, [2.5, 97.5]), atol=1e-14)
