import json
from hashlib import sha256

import pytest

from scripts import cascade_val_panel as panel


def _lines(rows):
    return b''.join((json.dumps(row, ensure_ascii=False) + '\n').encode() for row in rows)


@pytest.fixture
def snapshot():
    parent = [dict(id=f'00{i}', group_id=f'g{i}', split=split, source='fixture',
                   question=r'Giải $X^2-x=0$', gold='01')
              for i, split in enumerate(('train', 'val', 'test', 'val', 'val'))]
    parent_hash = sha256(_lines(parent)).hexdigest()
    view_hash = sha256(_lines(parent[1:])).hexdigest()
    order = ['002', '003', '001', '004']
    plan = dict(parent_dataset_sha256=parent_hash, dataset_sha256=view_hash, job_key='job',
                splits=['val', 'test'], collection_mode='cascade', ordered_ids=order,
                input_pins=[{'sha256': parent_hash}, {}, {}, {}, {'sha256': view_hash}],
                contract={'dataset_sha256': view_hash})
    slots = [dict(id=i, tier=t, slot_key=f'{i}/{t}') for i in order for t in ('local', 'flash', 'pro')]
    provenance = dict(dataset_sha256=view_hash, job_key='job', plan_sha256=panel._canonical_hash(plan),
                      slots_sha256=panel._canonical_hash(slots))
    # No test label needed to establish membership and provenance.
    records = [dict(id='002', provenance=provenance.copy()),
               dict(id='001', provenance=provenance.copy(), status='assigned', label=0, reason=None,
                    slot_status=dict(local='complete', flash='skipped_cascade', pro='skipped_cascade'),
                    skipped=['flash', 'pro'], correct_local=True, correct_flash=None, correct_pro=None,
                    response_sha256={})]
    for i, state in [('003', 'unknown_review'), ('004', 'incomplete')]:
        records.append(dict(id=i, provenance=provenance.copy(), status=state, label=None,
                            reason='ungraded_local' if i == '003' else 'pending', skipped=[],
                            slot_status=dict.fromkeys(panel.TIERS, 'unknown_review' if i == '003' else 'pending'),
                            correct_local=None, correct_flash=None, correct_pro=None, response_sha256={}))
    return parent, plan, records


def _load(snapshot):
    parent, plan, records = snapshot
    return panel._build_val_panel(_lines(records), _lines(parent), plan)


def test_val_only_preserves_strings_and_unknowns(snapshot):
    assigned, excluded = _load(snapshot)
    assert assigned.id.tolist() == ['001']
    assert assigned.gold.tolist() == ['01']
    assert assigned.question.tolist() == [r'Giải $X^2-x=0$']
    assert assigned.skipped.iloc[0] == ['flash', 'pro']
    assert assigned.correct_flash.isna().all() and assigned.correct_pro.isna().all()
    assert excluded.id.tolist() == ['003', '004']
    assert excluded.status.tolist() == ['unknown_review', 'incomplete']
    assert excluded.label.isna().all()


@pytest.mark.parametrize('change,error', [
    ({'id': '002'}, 'Duplicate export'), ({'id': 1}, 'outside'), ({'id': '000'}, 'outside'),
    ({'split': 'test'}, 'split mismatch'), ({'group_id': 'g2'}, 'group_id mismatch'),
    ({'label': None}, 'Invalid assigned'), ({'label': False}, 'Invalid assigned'),
    ({'label': 3}, 'outcome'), ({'correct_local': 1}, 'outcome'), ({'correct_local': False}, 'outcome'),
    ({'skipped': 'flash,pro'}, 'skipped'), ({'skipped': ['pro']}, 'skipped'),
    ({'correct_flash': False}, 'skipped'), ({'slot_status': {}}, 'slot_status'),
    ({'status': 'incomplete'}, 'Excluded'),
])
def test_reject_invalid_record(snapshot, change, error):
    snapshot[2][1].update(change)
    with pytest.raises(ValueError, match=error):
        _load(snapshot)


@pytest.mark.parametrize('field', ['dataset_sha256', 'plan_sha256', 'job_key', 'slots_sha256'])
def test_reject_wrong_provenance_even_on_exclusions(snapshot, field):
    snapshot[2][2]['provenance'][field] = snapshot[1]['parent_dataset_sha256']
    with pytest.raises(ValueError, match='provenance'):
        _load(snapshot)


@pytest.mark.parametrize('change,error', [({'id': '000'}, 'Duplicate dataset'),
                                         ({'group_id': 'g0'}, 'crosses splits'),
                                         ({'group_id': 'g2'}, 'crosses splits'),
                                         ({'split': 'test'}, 'view SHA-256')])
def test_reject_parent_drift_even_with_updated_parent_pin(snapshot, change, error):
    parent, plan, _ = snapshot
    parent[1].update(change)
    plan['parent_dataset_sha256'] = plan['input_pins'][0]['sha256'] = sha256(_lines(parent)).hexdigest()
    with pytest.raises(ValueError, match=error):
        _load(snapshot)


def test_parent_and_view_are_distinct_pins(snapshot):
    parent, plan, records = snapshot
    with pytest.raises(ValueError, match='Parent dataset'):
        panel._build_val_panel(_lines(records), _lines(parent[1:]), plan)
    plan['input_pins'][4]['sha256'] = plan['parent_dataset_sha256']
    with pytest.raises(ValueError, match='view SHA-256'):
        _load(snapshot)


def test_reject_missing_test_id_without_evaluating_test(snapshot):
    snapshot[2].pop(0)
    with pytest.raises(ValueError, match='export ID coverage'):
        _load(snapshot)


def test_reject_export_even_if_sidecar_matches_tampered_bytes(tmp_path):
    path = tmp_path / panel.EXPORT.name
    path.write_bytes(b'{}\n')
    digest = sha256(path.read_bytes()).hexdigest()
    (tmp_path / (path.name + '.sha256')).write_text(f'{digest}  {path.name}\n')
    with pytest.raises(ValueError, match='export SHA-256'):
        panel.load_cascade_val_panel(path)


@pytest.mark.skipif(not all(p.exists() for p in (panel.EXPORT, panel.PLAN, panel.DATASET)),
                    reason='Local cascade snapshot not installed')
def test_pinned_snapshot_read_only():
    assigned, excluded = panel.load_cascade_val_panel()
    assert len(assigned) == 475 and len(excluded) == 18
    assert set(assigned.split) == set(excluded.split) == {'val'}
    assert len(set(assigned.id) | set(excluded.id)) == 493
    assert assigned.label.value_counts().to_dict() == {0: 219, 1: 234, 2: 12, 3: 10}
    assert excluded.status.value_counts().to_dict() == {'unknown_review': 17, 'incomplete': 1}
    assert excluded.label.isna().all()
    for tier in panel.TIERS:
        assert assigned[f'correct_{tier}'].isna().equals(assigned.skipped.map(lambda tiers: tier in tiers))
