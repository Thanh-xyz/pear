import pandas as pd
import pytest

from scripts.val_paired_bounds_by_source import analyze


@pytest.fixture
def sample():
    routers = [f'r{i}' for i in range(5)]
    choices = pd.DataFrame([
        ('01', 'a', '0', '1', 'flash', 'skipped', 'null'),
        ('1', 'b', '0', '2', 'pro', 'skipped', 'null'),
        ('2', 'c', '1', '1', 'flash', 'observed', 'True'),
        ('3', 'd', '2', '0', 'local', 'observed', 'False'),
        ('4', 'd', '3', '2', 'pro', 'observed', 'False'),
    ], columns=['id', 'source', 'label', 'choice', 'tier', 'correctness_status', 'correct'])
    details = pd.concat([choices.assign(group_id=choices.id, router=r) for r in routers], ignore_index=True)
    totals = pd.DataFrame([
        ('B0', 5, 1, 0, -1, 1, -.2, .2),
        ('B1', 5, 2, 1, -1, 1, -.2, .2),
        ('B2', 5, 2, 1, -2, 1, -.4, .2),
    ], columns=['baseline', 'assigned_n', 'same_tier_n', 'same_tier_skipped_n',
                'delta_lower_count', 'delta_upper_count', 'delta_lower_bound', 'delta_upper_bound'])
    return details, pd.concat([totals.assign(router=r) for r in routers], ignore_index=True), routers


def test_paired_by_source(sample):
    details, totals, names = sample
    rows = analyze(details.sample(frac=1, random_state=42), totals, names, n=5)
    assert len(rows) == 60
    assert not rows.duplicated(['router', 'baseline', 'source']).any()
    # a: shared Flash cancels against B1; b: both unknown but different slots.
    # d: label 3 gives zero, still halves the B2 loss on this two-ID source.
    expected = {
        'B0': [(0, 0, -1, 0), (0, 0, -1, 0), (0, 0, 1, 1), (1, 0, 0, 0)],
        'B1': [(1, 1, 0, 0), (0, 0, -1, 1), (1, 0, 0, 0), (0, 0, 0, 0)],
        'B2': [(0, 0, -1, 1), (1, 1, 0, 0), (0, 0, 0, 1), (1, 0, -1, -1)],
    }
    for r in rows.itertuples():
        same, shared, lo, hi = expected[r.baseline]['abcd'.index(r.source)]
        n = 2 if r.source == 'd' else 1
        assert (r.assigned_n, r.same_tier_n, r.same_tier_skipped_n) == (n, same, shared)
        assert (r.delta_lower_count, r.delta_upper_count) == (lo, hi)
        assert (r.delta_lower_bound, r.delta_upper_bound) == (lo / n, hi / n)
        assert (r.delta_width_count, r.delta_width, r.width_contribution) == (hi-lo, (hi-lo)/n, (hi-lo)/5)


@pytest.mark.parametrize('field,value', [('id', '1'), ('id', 'other'), ('source', 'd'),
                                         ('group_id', 'wrong'), ('correct', 'False'),
                                         ('tier', 'local'), ('split', 'test'), ('status', 'unknown_review')])
def test_invalid_panel(sample, field, value):
    sample[0].loc[0, field] = value
    with pytest.raises(ValueError):
        analyze(*sample, n=5)


def test_missing_router(sample):
    details, totals, routers = sample
    with pytest.raises(ValueError, match='five'):
        analyze(details[details.router != routers[0]], totals, routers, n=5)


@pytest.mark.parametrize('field', ['assigned_n', 'same_tier_n', 'same_tier_skipped_n',
                                   'delta_lower_count', 'delta_upper_count', 'delta_upper_bound'])
def test_reject_inconsistent_reference(sample, field):
    sample[1].loc[0, field] += 1
    with pytest.raises(ValueError, match='AP9961'):
        analyze(*sample, n=5)
