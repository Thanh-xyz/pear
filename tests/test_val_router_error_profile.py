import json

import pandas as pd
import pytest

from scripts import val_router_error_profile as profile


def panel(*labels):
    tiers = profile.diag.TIERS
    rows = []
    for i, label in enumerate(labels):
        rows.append(dict(
            id=f'00{i}', group_id=f'g{i}', split='val', source='math_vi', status='assigned',
            label=label, reason='', provenance={}, response_sha256={}, skipped=list(tiers[label+1:]),
            slot_status={t: 'complete' if j <= label else 'skipped_cascade' for j, t in enumerate(tiers)},
            **{f'correct_{t}': j == label if j <= label else None for j, t in enumerate(tiers)},
        ))
    return pd.DataFrame(rows)


def test_skipped_all_wrong_and_empty_sources():
    frame = panel(0, 0, 1, 2, 1, 3)
    frame.loc[5, 'source'] = 'vigsm8k'
    details = profile.classify(frame, [1, 2, 2, 0, 1, 2], 'router')
    assert details.error_type.tolist() == ['over_other', 'over_pro', 'over_pro', 'under', 'exact', 'all_wrong']
    assert details.correctness_status.tolist() == ['skipped'] * 3 + ['observed'] * 3
    assert details.correct.isna().tolist() == [True] * 3 + [False] * 3
    assert details.correct.tolist()[3:] == [False, True, False]
    matrix, rates = profile.aggregate(details, pd.DataFrame({'source': ['vnhsge']}))
    assert matrix.shape[0] == 15
    assert matrix[matrix.source == 'vnhsge'].row_total.tolist() == [0, 0, 0]
    rates = rates.set_index('source')
    assert rates.loc['vnhsge', 'excluded_n'] == 1
    assert rates.loc['vigsm8k', 'all_wrong_n'] == 1
    assert rates.loc[['vnhsge', 'vigsm8k']].filter(regex='_rate$').isna().all().all()
    assert rates.loc['TOTAL', 'over_rate'] == 3/5
    assert rates.loc['TOTAL', 'over_pro_rate'] == 2/5
    assert rates.loc['TOTAL', 'over_other_rate'] == 1/5


@pytest.mark.parametrize('choice', [-1, 3, True, 1.0, None])
def test_invalid_choice(choice):
    with pytest.raises(ValueError, match='choice'):
        profile.classify(panel(3), [choice], 'router')


def test_duplicate_nonval_and_replay_drift():
    frame = panel(1, 2)
    with pytest.raises(ValueError, match='unique val'):
        profile.classify(frame.assign(id='same'), [1, 2], 'router')
    with pytest.raises(ValueError, match='unique val'):
        profile.classify(frame.assign(split='test'), [1, 2], 'router')
    expected = profile.diag.summarize(frame, [1, 2])
    with pytest.raises(ValueError, match='min_tier_matches'):
        profile.classify(frame, [2, 1], 'router', expected)


def test_real_replay_margins_and_hashes(tmp_path):
    out = tmp_path / 'profile'
    profile.run(out)
    meta = json.loads((out / 'manifest.json').read_text())
    assert (meta['seed'], meta['diagnostic_threshold'], meta['train_assigned']) == (42, .5, 724)
    assert meta['selection_or_lock'] is False and meta['test_evaluated'] == 0
    assert meta['val_excluded'] == 18 and meta['cost_usd'] is None
    for file, checksum in meta['output_sha256'].items():
        assert profile.diag.digest(out / file) == checksum
    matrix = pd.read_csv(out / 'matrix.csv')
    rates = pd.read_csv(out / 'error_rates.csv')
    details = pd.read_csv(out / 'by_id.csv', dtype={'id': str, 'group_id': str})
    assert len(details) == 2375 and not details.duplicated(['router', 'id']).any()
    assert details.id.nunique() == 475
    assert set(details) == {'id', 'group_id', 'source', 'router', 'label', 'choice', 'tier',
                            'error_type', 'correctness_status', 'correct', 'val_excluded_total',
                            'test_excluded_total'}
    assert details.correct.isna().equals(details.correctness_status.eq('skipped'))
    assert len(matrix) == 75 and len(rates) == 25
    assert (rates.under_n + rates.exact_n + rates.over_n).equals(rates.solvable_denominator)
    assert (rates.over_pro_n + rates.over_other_n).equals(rates.over_n)
    labels = [f'label_{i}' for i in range(4)]
    assert matrix[labels].sum(axis=1).equals(matrix.row_total)
    for ref in pd.read_csv(profile.ROUTERS).itertuples():
        block = matrix[matrix.router == ref.router]
        total = block[block.source == 'TOTAL'].set_index('choice')[labels]
        assert total.sum(axis=1).tolist() == [ref.pred_local, ref.pred_flash, ref.pred_pro]
        assert total.sum().tolist() == [219, 234, 12, 10]
        assert total.equals(block[block.source != 'TOTAL'].groupby('choice')[labels].sum())
        rows = rates[rates.router == ref.router].set_index('source')
        assert rows.loc['TOTAL', 'exact_n'] == ref.min_tier_matches
        assert rows.loc['TOTAL', 'solvable_denominator'] == 465
        assert rows.drop('TOTAL').excluded_n.sum() == 18
        for source in profile.SOURCES:
            subset = details[(details.router == ref.router) & (details.source == source)]
            cells = pd.crosstab(subset.choice, subset.label).reindex(index=range(3), columns=range(4), fill_value=0)
            assert (cells.to_numpy() == block[block.source == source][labels].to_numpy()).all()
