import json
from hashlib import sha256

import pytest

from scripts import prepare_tutor_val_panel as tutor


def read_rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


@pytest.fixture
def rows():
    return read_rows(tutor.INPUT / 'questions.jsonl')


def test_order_independent(rows):
    expected = tutor._select(rows)[1]
    assert expected.equals(tutor._select(rows[::-1])[1])


@pytest.mark.parametrize('key', ['id', 'group_id'])
def test_duplicate(rows, key):
    rows[1][key] = rows[0][key]
    with pytest.raises(ValueError, match=f'Duplicate {key}'):
        tutor._select(rows)


@pytest.mark.parametrize('key,value', [
    ('split', 'train'), ('split', 'test'), ('label', 1), ('label', 4),
    ('label', '2'), ('label', 2.0), ('label', True), ('gold', 7), ('id', 1),
])
def test_invalid(rows, key, value):
    rows[0][key] = value
    with pytest.raises(ValueError):
        tutor._select(rows)


@pytest.mark.parametrize('name', ['manifest.json', 'questions.jsonl'])
def test_mismatch(tmp_path, monkeypatch, name):
    for file in ('manifest.json', 'questions.jsonl'):
        data = (tutor.INPUT / file).read_bytes()
        (tmp_path / file).write_bytes(data + (b'\n' if file == name else b''))
    monkeypatch.setattr(tutor, 'INPUT', tmp_path)
    with pytest.raises(ValueError, match='SHA-256 mismatch'):
        tutor.prepare(tmp_path / 'out')
    assert not (tmp_path / 'out').exists()


def test_offline_panel(tmp_path, rows):
    manifest = tutor.prepare(tmp_path)
    assert manifest == tutor.prepare(tmp_path) == json.loads((tmp_path / 'manifest.json').read_bytes())
    for name, digest in manifest['output_sha256'].items():
        assert sha256((tmp_path / name).read_bytes()).hexdigest() == digest
    selected = read_rows(tmp_path / 'questions.jsonl')
    ids = {row['id'] for row in selected}
    assert len(selected) == len(ids) == len({r['group_id'] for r in selected}) == 20
    assert all(r in rows for r in selected)
    assert manifest['excluded_ids'] == sorted({r['id'] for r in rows} - ids)
    assert manifest['after']['by_source_label'] == {
        'math_vi': {'2': 1, '3': 0}, 'vigsm8k': {'2': 7, '3': 6},
        'vimathqa': {'2': 2, '3': 3}, 'vnhsge': {'2': 1, '3': 0},
    }
    jobs = read_rows(tmp_path / 'invocations.jsonl')
    assert len(jobs) == manifest['invocations'] == 40
    assert jobs == [{'id': identity, 'config': 'C3', 'mode': mode, 'split': 'val',
                     'status': 'not_run', 'review_status': 'not_reviewed'}
                    for identity in sorted(ids) for mode in ('full', 'hint')]
    (tmp_path / 'questions.jsonl').write_bytes(b'changed')
    with pytest.raises(ValueError, match='Refusing overwrite'):
        tutor.prepare(tmp_path)
