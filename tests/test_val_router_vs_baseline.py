import pandas as pd
import pytest

from scripts.val_router_vs_baseline import analyze


@pytest.fixture
def sample():
    names = [f'router{i}' for i in range(5)]
    choices = [
        ('01', '0', '1', 'flash', 'skipped', 'null'),
        ('1', '0', '2', 'pro', 'skipped', 'null'),
        ('02', '1', '1', 'flash', 'observed', 'True'),
        ('03', '2', '0', 'local', 'observed', 'False'),
        ('04', '3', '2', 'pro', 'observed', 'False'),
    ]
    block = pd.DataFrame(choices, columns=['id', 'label', 'choice', 'tier', 'correctness_status', 'correct'])
    block = block.assign(group_id=block.id, source='fixture', val_excluded_total='18', test_excluded_total='29')
    details = pd.concat([block.assign(router=name) for name in names], ignore_index=True)
    routers = pd.DataFrame(dict(router=names, assigned_n=5, pred_local=1, pred_flash=2, pred_pro=2,
                                observed_correct=1, observed_n=3, skipped_n=2, lower_bound=.2, upper_bound=.6))
    baselines = pd.DataFrame([
        ('B0', 'local', 5, 2, 3, 0, 5, .4, .4),
        ('B1', 'flash', 5, 1, 2, 2, 3, .2, .6),
        ('B2', 'pro', 5, 1, 1, 3, 2, .2, .8),
    ], columns=['baseline', 'tier', 'panel_n', 'observed_correct', 'observed_wrong',
                'unobserved', 'observed_n', 'lower_bound', 'upper_bound'])
    return details, routers, baselines, names


def test_paired_bounds(sample):
    details, routers, baselines, names = sample
    pairs = analyze(details.sample(frac=1, random_state=42), routers, baselines, names, n=5)
    assert len(pairs) == 15 and not pairs.duplicated(['router', 'baseline']).any()
    # B1 cancels Flash on '01' but not Pro vs Flash on '1'; B2 reverses this.
    # Label 3 contributes zero even for different tiers, and remains in n.
    expected = {'B0': (1, 0, -1, 1), 'B1': (2, 1, -1, 1), 'B2': (2, 1, -2, 1)}
    for row in pairs.itertuples():
        same, shared, low, high = expected[row.baseline]
        assert (row.assigned_n, row.same_tier_n, row.same_tier_skipped_n) == (5, same, shared)
        assert (row.delta_lower_count, row.delta_upper_count) == (low, high)
        assert (row.delta_lower_bound, row.delta_upper_bound) == (low / 5, high / 5)


@pytest.mark.parametrize('field,value', [('id', '1'), ('id', 'other'), ('group_id', 'wrong'),
                                         ('label', '3'), ('correct', 'False'), ('split', 'train'),
                                         ('status', 'incomplete')])
def test_invalid_panel(sample, field, value):
    sample[0].loc[0, field] = value
    with pytest.raises(ValueError):
        analyze(*sample, n=5)


@pytest.mark.parametrize('index,field', [(1, 'pred_flash'), (1, 'observed_correct'),
                                         (2, 'unobserved'), (2, 'upper_bound')])
def test_marginal_mismatch(sample, index, field):
    sample[index].loc[0, field] += 1
    with pytest.raises(ValueError, match='Marginal'):
        analyze(*sample, n=5)
