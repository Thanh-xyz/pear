import json
from hashlib import sha256

import pytest

from scripts import prepare_chain_val_panel as packet
from scripts.run_chains import select_hard_questions


@pytest.fixture(scope='module')
def snapshot():
    return packet.panel.load_cascade_val_panel()


@pytest.mark.parametrize('key,value,error', [
    ('split', 'test', 'split'), ('split', 'train', 'split'),
    ('label', None, 'label'), ('label', '2', 'label'), ('label', 2.0, 'label'),
    ('label', True, 'label'), ('status', 'unknown_review', 'status'),
    ('status', 'incomplete', 'status'), ('gold', 1, 'text'),
])
def test_invalid_row(snapshot, key, value, error):
    assigned, excluded = snapshot
    changed = assigned.astype({'label': object})
    changed.at[assigned.index[assigned.label == 2][0], key] = value
    with pytest.raises(ValueError, match=error):
        packet._select(changed, excluded)


def test_duplicate_and_wrong_membership_same_counts(snapshot):
    assigned, excluded = snapshot
    changed = assigned.copy()
    easy, hard = [assigned.index[assigned.label == n][0] for n in (0, 3)]
    changed.at[hard, 'id'] = assigned.at[easy, 'id']
    with pytest.raises(ValueError, match='Duplicate'):
        packet._select(changed, excluded)
    changed.at[easy, 'id'] = assigned.at[hard, 'id']
    with pytest.raises(ValueError, match='membership'):
        packet._select(changed, excluded)


def test_wrong_pin(tmp_path, monkeypatch):
    monkeypatch.setattr(packet, 'DATASET_SHA256', '0' * 64)
    with pytest.raises(ValueError, match='SHA-256'):
        packet.prepare(tmp_path)
    assert not list(tmp_path.iterdir())


def test_offline_packet(snapshot, tmp_path):
    assigned, excluded = snapshot
    expected = select_hard_questions(assigned.to_dict('records'))
    manifest = packet.prepare(tmp_path)
    path = tmp_path / packet.PACKET
    raw = path.read_bytes()
    rows = [json.loads(line) for line in raw.splitlines()]
    assert len(rows) == manifest['ids'] == manifest['groups'] == 22
    assert manifest['by_label'] == {'2': 12, '3': 10}
    assert manifest['excluded'] == len(excluded) == 18
    assert manifest['output_sha256'][packet.PACKET] == sha256(raw).hexdigest()
    assert json.loads((tmp_path / 'manifest.json').read_bytes()) == manifest
    assert rows == sorted([{**{k: r[k] for k in (*packet.panel.FIELDS, 'label')},
                            'review_status': 'not_reviewed'} for r in expected], key=lambda r: r['id'])
    assert all(r['split'] == 'val' and isinstance(r['gold'], str) and isinstance(r['id'], str)
               for r in rows)
    assert packet.prepare(tmp_path) == manifest
    path.write_bytes(raw[:-1])
    with pytest.raises(ValueError, match='SHA-256'):
        packet.prepare(tmp_path)
