"""AP251 UI contract; fixtures are never human/judge evidence."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/79_tutor_blind_review_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


@pytest.fixture(scope='module')
def namespace(tmp_path_factory):
    import eval.tutor_blind_review as helper
    from src import reporting
    from types import SimpleNamespace
    calls = []
    patch = pytest.MonkeyPatch()
    for name in ('build_blind_review', 'import_blind_ratings'):
        original = getattr(helper, name)

        def spy(*args, _name=name, _original=original, **kwargs):
            calls.append(_name)
            return _original(*args, **kwargs)

        patch.setattr(helper, name, spy)

    def blocked(*args, **kwargs):
        raise AssertionError('network forbidden')

    patch.setattr(socket, 'create_connection', blocked)
    patch.setattr(socket, 'getaddrinfo', blocked)
    target = tmp_path_factory.mktemp('blind-review')
    patch.setattr(reporting, 'new_report_run', lambda *a, **k: SimpleNamespace(artifact_dir=target))
    patch.chdir(ROOT / 'notebooks')
    ns = {}
    try:
        for cell in json.loads(NOTEBOOK.read_text())['cells']:
            if cell['cell_type'] == 'code':
                exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
        ns['_calls'] = calls
        yield ns
    finally:
        patch.undo()


def test_clean_kernel_outputs(executed):
    code = [c for c in executed.cells if c.cell_type == 'code']
    outputs = [o for c in code for o in c.outputs]
    assert all(c.execution_count is not None for c in code)
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert any('text/html' in o.get('data', {}) for o in outputs)
    assert 'fixture_sha256' in json.dumps(outputs)
    preview = next(c for c in executed.cells if c.id == 'reviewer-preview')
    text = json.dumps(preview.outputs)
    assert 'synthetic-A' not in text and 'synthetic-B' not in text
    assert 'mapping_hash' not in text and 'packet_hash' not in text


def test_roundtrip_and_audience_boundary(namespace):
    ns = namespace
    assert 'build_blind_review' in ns['_calls']
    assert ns['_calls'].count('import_blind_ratings') == 1
    sheet, mapping, ratings = ns['sheet'], ns['mapping'], ns['ratings']
    assert len(sheet) == len(ratings) == 4
    assert ns['returned'][0]['review_id'] == sheet[-1]['review_id']
    binding = {r['review_id']: r for r in mapping['entries']}
    # Compare each individual score to the identity bound by review_id, not position.
    expected = {(binding[r['review_id']]['config'], binding[r['review_id']]['id'],
                 binding[r['review_id']]['mode']): r['scores'] for r in ns['returned']}
    assert {(r['config'], r['id'], r['mode']): r['scores'] for r in ratings} == expected
    assert {r['id'] for r in ratings} == {'001'}
    assert {r['reviewer_kind'] for r in ratings} == {'fixture'}
    assert all(r['review_status'] == 'not_reviewed' for r in sheet)
    assert all(all(v is None for v in r['scores'].values()) for r in sheet)
    assert all(i['review_status'] == 'not_reviewed' for i in ns['packet']['items'])
    assert len(ns['fixture_sha256']) == 64
    assert ns['manifest']['human_judge_agreement'] is None
    assert ns['coverage']['denominator'].tolist() == [4, 4]
    assert ns['coverage']['not_reviewed'].tolist() == [4, 0]
    assert ns['coverage']['fixture_imported'].tolist() == [0, 4]
    public = json.loads(ns['sheet_path'].read_text())
    assert public == sheet
    assert list(ns['public_dir'].iterdir()) == [ns['sheet_path']]
    assert all(not {'config', 'id', 'mapping', 'packet_hash'} & row.keys() for row in public)
    assert 'do not send this notebook' in NOTEBOOK.read_text()


@pytest.mark.parametrize('change', ['missing', 'duplicate', 'content', 'blank', 'human', 'judge'])
def test_reject_invalid_return(namespace, change):
    ns = namespace
    rows = deepcopy(ns['returned'])
    if change == 'missing':
        rows.pop()
    elif change == 'duplicate':
        rows.append(deepcopy(rows[0]))
    elif change == 'content':
        rows[0]['response'] += 'modified'
    elif change == 'blank':
        rows = deepcopy(ns['sheet'])
    with pytest.raises(ValueError):
        ns['import_blind_ratings'](ns['packet'], ns['mapping'], rows,
                                   reviewer_kind=change if change in {'human', 'judge'} else 'fixture',
                                   reference_mapping=ns['trusted_mapping'])
