import json

import pandas as pd
import pytest

from scripts import val_router_diagnostics as diag


def panel(*labels):
    rows = []
    for i, y in enumerate(labels):
        slots = {t: 'complete' if j <= y else 'skipped_cascade' for j, t in enumerate(diag.TIERS)}
        rows.append(dict(id=str(i), group_id=f'g{i}', split='val', status='assigned', label=y,
                         reason='', slot_status=slots, skipped=list(diag.TIERS[y+1:]),
                         provenance={}, response_sha256={},
                         **{f'correct_{t}': j == y if j <= y else None
                            for j, t in enumerate(diag.TIERS)}))
    return pd.DataFrame(rows)


@pytest.mark.parametrize('splits', [None, ['val', pd.NA], ['train'] * 2, ['test'] * 2,
                                   ['val', 'train'], ['val', 'test']],
                         ids=['missing', 'null', 'train', 'test', 'mixed-train', 'mixed-test'])
def test_summarize_requires_val_only(splits):
    df = panel(0, 1)
    if splits is None:
        del df['split']
    else:
        df['split'] = pd.array(splits, dtype='string')
    with pytest.raises(ValueError, match="split='val'"):
        diag.summarize(df, [0, 1], [.9, .3])


def test_all_wrong_is_observed_but_has_no_minimum_tier():
    result = diag.summarize(panel(3), [2])
    assert result['observed_n'] == result['all_wrong_n'] == 1
    assert result['observed_accuracy'] == result['min_tier_n'] == 0
    assert result['min_tier_agreement'] is None
    assert result['local_auc'] is None and result['local_auc_reason']


def test_different_observation_masks_and_unknown_cost():
    df = panel(0, 1, 2, 3)
    low = diag.summarize(df, [0] * 4, [.9, .3, .2, .1])
    high = diag.summarize(df, [2] * 4, [.9, .3, .2, .1])
    assert low['observed_n'] == 4 and high['observed_n'] == 2
    assert low['observed_accuracy'] == .25 and high['observed_accuracy'] == .5
    assert low['min_tier_agreement'] == high['min_tier_agreement'] == 1/3
    assert low['min_tier_n'] == high['min_tier_n'] == 3
    assert low['skipped_n'] == 0 and high['skipped_n'] == 2
    assert high['skipped_rate'] == .5 and high['assigned_accuracy'] is None
    assert low['local_auc'] == high['local_auc'] == 1 and high['local_auc_n'] == 4
    for key in ('accuracy', 'cost_usd', 'apgr', 'cpt'):
        assert low[key] is None and low[key.removesuffix('_usd') + '_reason']
    assert diag.summarize(panel(0), [1])['observed_accuracy'] is None


def test_unknown_and_invalid_skipped_not_counted_as_wrong():
    df = panel(0)
    df.loc[0, 'status'] = 'unknown_review'
    with pytest.raises(ValueError, match='assigned'):
        diag.summarize(df, [0])
    df.loc[0, 'status'] = 'assigned'
    df.loc[0, 'correct_flash'] = False
    with pytest.raises(ValueError, match='skipped'):
        diag.summarize(df, [1])


def test_train_identity_and_group_leakage():
    train = panel(1)
    train['split'], train['id'], train['question'], train['source'] = 'train', 'T', 'q', 's'
    train['correct_pro'] = False
    parent = {'T': train.iloc[0].to_dict()}
    val = panel(0)
    with pytest.raises(ValueError, match='group overlap'):
        diag.validate_train(train, parent, val)
    val['group_id'] = 'other'
    diag.validate_train(train, parent, val)
    with pytest.raises(ValueError, match='identity'):
        diag.validate_train(train.assign(question='changed'), parent, val)
    with pytest.raises(ValueError, match='IDs'):
        diag.validate_train(train, parent, val.assign(id='T'))


def test_reject_changed_hash(tmp_path):
    path = tmp_path / 'input'
    path.write_bytes(b'changed')
    with pytest.raises(ValueError, match='SHA-256'):
        diag.checked_bytes(path, '0' * 64)


@pytest.mark.skipif(not all(p.exists() for p in (diag.EXPORT, diag.PLAN, diag.DATASET, diag.TRAIN,
                                                diag.BGE)), reason='Pinned offline assets absent')
def test_real_val_only(tmp_path):
    out = tmp_path / 'diagnostics'
    rows = diag.run(out)
    manifest = json.loads((out / 'manifest.json').read_text())
    assert manifest['train_assigned'] == 724 and manifest['val_assigned'] == 475
    assert manifest['val_excluded'] == 18 and manifest['test_evaluated'] == 0
    assert manifest['selection_or_lock'] is False
    assert json.loads((out / 'routers.json').read_text()) == rows
    assert set(p.name for p in out.iterdir()) == {'routers.json', 'routers.csv', 'manifest.json'}
    for name, checksum in manifest['output_sha256'].items():
        assert diag.digest(out / name) == checksum
    assert [r['router'] for r in rows] == list(diag.ROUTERS)
    for r in rows:
        assert sum(r['pred_' + t] for t in diag.TIERS) == r['observed_n'] + r['skipped_n'] == 475
        assert r['min_tier_n'] == 465 and r['all_wrong_n'] == 10
        assert 0 <= r['cpu_p50_ms'] <= r['cpu_p95_ms']
        assert (r['local_auc'] is None) == (r['router'] == 'R1_rule')
