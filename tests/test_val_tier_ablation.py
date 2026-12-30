import json
from hashlib import sha256

import pandas as pd
import pytest

from scripts import val_tier_ablation as ab


def test_paired_cancellation_and_moved_labels():
    block = pd.DataFrame([
        ('01', '0', '2', 'pro', 'skipped', 'null'),
        ('02', '0', '1', 'flash', 'skipped', 'null'),
        ('03', '0', '0', 'local', 'observed', 'True'),
        ('04', '1', '0', 'local', 'observed', 'False'),
        ('05', '2', '0', 'local', 'observed', 'False'),
        ('06', '3', '0', 'local', 'observed', 'False'),
        ('07', '1', '1', 'flash', 'observed', 'True'),
    ], columns=['id', 'label', 'choice', 'tier', 'correctness_status', 'correct'])
    three, two, pair = ab.compare_router(block)
    assert (pair['same_tier_n'], pair['same_tier_skipped_n']) == (3, 2)
    assert (pair['delta_lower_bound'], pair['delta_upper_bound']) == (-1/7, 0)
    assert (three['observed_correct'], three['skipped_n']) == (2, 2)
    assert (two['observed_correct'], two['skipped_n']) == (2, 3)
    assert two['pred_pro'] == three['pred_pro'] == 1
    assert pair['avoided_rate_of_two'] == 4/7
    _, _, unchanged = ab.compare_router(block.iloc[:2])
    assert unchanged['delta_lower_count'] == unchanged['delta_upper_count'] == 0
    _, _, all_wrong = ab.compare_router(block.iloc[[5]])
    assert all_wrong['delta_lower_count'] == all_wrong['delta_upper_count'] == 0
    block.at[0, 'correct'] = 'False'
    with pytest.raises(ValueError, match='outcome'):
        ab.compare_router(block)


def test_bad_input_hash(tmp_path):
    file = tmp_path / 'by_id.csv'
    file.write_bytes(b'unpinned')
    with pytest.raises(ValueError, match='SHA-256'):
        ab.checked_bytes(file, ab.PINS[ab.DETAILS])


@pytest.mark.parametrize('mutation,reason', [('duplicate', 'duplicate'), ('other_id', 'provenance'),
                                            ('missing', '475'), ('counts', 'AP9602'), ('router', 'five')])
def test_reject_bad_provenance_or_coverage(mutation, reason):
    meta, rows, ref = ab.load_inputs()
    if mutation == 'duplicate':
        rows.at[0, 'id'] = rows.at[1, 'id']
    elif mutation == 'other_id':
        rows.at[0, 'id'] = 'not-in-panel'
    elif mutation == 'missing':
        rows = rows.iloc[1:]
    elif mutation == 'counts':
        ref.at[0, 'pred_local'] += 1
    else:
        ref = ref.iloc[1:]
    with pytest.raises(ValueError, match=reason):
        ab.analyze(rows, ref, meta['routers'])


def test_real_val_against_ap9602_and_ap9603(tmp_path):
    output = tmp_path / 'audit'
    ab.run(output)
    manifest = json.loads((output / 'manifest.json').read_text())
    for name, digest in manifest['output_sha256'].items():
        assert sha256((output / name).read_bytes()).hexdigest() == digest
    policies = pd.read_csv(output / 'policies.csv')
    pairs = pd.read_csv(output / 'paired.csv').set_index('router')
    assert len(policies) == 10 and len(pairs) == 5
    for table in (policies, pairs):
        assert table.val_excluded_total.eq(18).all() and table.test_excluded_total.eq(29).all()
        assert table[['cost_usd', 'cost_savings_rate']].isna().all().all()
        assert table.cost_reason.notna().all()
    three = policies[policies.policy == 'three_tier'].set_index('router')
    two = policies[policies.policy == 'local_to_flash'].set_index('router')
    ref = pd.read_csv(ab.BOUNDS).set_index('router')
    pd.testing.assert_frame_equal(three[list(ab.COUNTS)], ref[list(ab.COUNTS)])
    assert two.pred_local.eq(0).all() and two.cloud_calls.eq(475).all()
    assert two.pred_flash.equals(ref.pred_flash + ref.pred_local) and two.pred_pro.equals(ref.pred_pro)
    assert (two.cloud_calls - three.cloud_calls).equals(ref.pred_local)
    assert pairs.cloud_calls_avoided.tolist() == [58, 295, 251, 256, 261]
    assert pairs.avoided_rate_of_two.tolist() == pytest.approx(ref.pred_local / 475)
    rows = pd.read_csv(ab.DETAILS, dtype={'id': str})
    for router, block in rows.groupby('router'):
        moved = block[block.tier == 'local']
        lower = -int(moved.label.eq(1).sum())
        upper = lower + int(moved.label.eq(0).sum())
        assert pairs.at[router, 'delta_lower_bound'] == pytest.approx(lower / 475)
        assert pairs.at[router, 'delta_upper_bound'] == pytest.approx(upper / 475)
        assert pairs.at[router, 'same_tier_skipped_n'] == ref.at[router, 'skipped_n']
