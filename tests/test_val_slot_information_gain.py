import json
from hashlib import sha256

import pandas as pd
import pytest

from scripts import val_slot_information_gain as gain


ROUTERS = ['a', 'b', 'c', 'd', 'e']


@pytest.fixture
def details():
    # '01' lacks Flash and Pro, '1' only Pro; label 3 stays in the denominator.
    rows = []
    for router, choices in zip(ROUTERS, ['122', '200', '111', '110', '000'], strict=True):
        for key, label, choice in zip(['01', '1', '03'], '013', choices, strict=True):
            rows.append(dict(router=router, id=key, group_id=key, source='s', label=label,
                             choice=choice, tier=('local', 'flash', 'pro')[int(choice)],
                             correctness_status='skipped' if choice > label else 'observed'))
    return pd.DataFrame(rows)


def test_shared_slot_cancels_even_before_observation(details):
    result = gain.simulate(details, ROUTERS).set_index(['router', 'baseline', 'scenario'])
    assert result.loc[('c', 'B1', 'none'), 'shared_slots'] == 1
    assert result.loc[('c', 'B1', 'none'), 'remaining_width_count'] == 0
    flash = result.loc['a', 'B1', 'flash_only']
    assert (flash.pair_added_slots, flash.width_reduction_count, flash.remaining_width) == (1, 0, 1 / 3)
    assert result.loc[('a', 'B1', 'pro_only'), 'remaining_width'] == 0


def test_two_tiers_on_one_id_and_label_three(details):
    table = gain.simulate(details, ROUTERS)
    pair = table.loc[table.router.eq('a') & table.baseline.eq('B2')].set_index('scenario')
    # Shared Pro on '1' cancels, but Flash and Pro on '01' are independent unknowns.
    assert pair.remaining_width_count.to_dict() == {'none': 2, 'flash_only': 1, 'pro_only': 1, 'both': 0}
    assert pair.at['none', 'remaining_ids'] == 1
    assert pair.at['none', 'remaining_width'] == 2 / 3
    assert pair.at['both', 'width_reduction'] == 2 / 3
    assert pair.at['both', 'pair_added_slots'] == 3
    assert pair.at['both', 'pair_added_ids'] == 2
    assert table.assigned_n.eq(3).all()


def test_distinct_across_policies_and_monotonicity(details):
    table = gain.simulate(details.sample(frac=1, random_state=3), ROUTERS)
    assert len(table) == 60
    assert set(zip(table.scenario, table.scenario_slots, table.scenario_ids)) == {
        ('none', 0, 0), ('flash_only', 1, 1), ('pro_only', 2, 2), ('both', 3, 2)}
    widths = table.pivot(index=['router', 'baseline'], columns='scenario', values='remaining_width')
    for tier in ('flash_only', 'pro_only'):
        assert widths[tier].between(widths['both'], widths.none).all()
    assert widths['both'].eq(0).all()


def test_duplicates_and_incomplete_panel(details):
    for invalid in (pd.concat([details, details.iloc[[0]]]), details.iloc[1:]):
        with pytest.raises(ValueError):
            gain.simulate(invalid, ROUTERS)


@pytest.mark.parametrize('column,value', [('tier', 'pro'), ('choice', '3'), ('label', '2'),
                                          ('correctness_status', 'observed'), ('source', 'another'),
                                          ('split', 'train'), ('status', 'incomplete')])
def test_invalid_input(details, column, value):
    details.loc[0, column] = value
    with pytest.raises(ValueError):
        gain.simulate(details, ROUTERS)


@pytest.mark.skipif(not all(p.is_file() for p in gain.PINS), reason='Local frozen val inputs unavailable')
def test_pinned_output_and_references(tmp_path):
    out = tmp_path / 'audit'
    gain.run(out)
    csv, manifest = out / 'information_gain.csv', out / 'manifest.json'
    assert set(out.iterdir()) == {csv, manifest}
    meta = json.loads(manifest.read_text())
    assert meta['output_sha256'] == {csv.name: sha256(csv.read_bytes()).hexdigest()}
    assert meta['mode'] == 'offline_assigned_val_only' and meta['test_evaluated'] == 0
    table = pd.read_csv(csv)
    assert len(table) == 60 and table.assigned_n.eq(475).all()
    assert not {'id', 'correct', 'accuracy', 'cost_usd'}.intersection(table)
    assert set(zip(table.scenario, table.scenario_slots, table.scenario_ids)) == {
        ('none', 0, 0), ('flash_only', 219, 219), ('pro_only', 453, 453), ('both', 672, 453)}
    assert table.loc[table.scenario.eq('both'), 'remaining_width_count'].eq(0).all()
    paired = pd.read_csv(gain.PAIRED)
    paired.loc[0, 'delta_upper_count'] += 1
    with pytest.raises(ValueError, match='AP9961'):
        gain._check_pairs(paired, table)
    inv = pd.read_csv(gain.INVENTORY / 'inventory.csv')
    inv.loc[inv.policy.eq('routers_union'), 'missing_ids'] += 1
    details = pd.read_csv(gain.PROFILE / 'by_id.csv', dtype=str, keep_default_na=False)
    with pytest.raises(ValueError, match='AP9964'):
        gain.simulate(details, meta['routers'], inventory=inv)
    with pytest.raises(FileExistsError):
        gain.run(out)
