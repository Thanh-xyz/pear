"""AP284: fresh-kernel network denial, helper parity and immutable replay UI."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from examples import cache_val_lock_offline as helper

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_validation_lock_offline.ipynb'
BASE = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP284'
METRICS = ['theta', 'require_same_numbers', 'total_queries', 'correct_entry_hits',
           'wrong_entry_hits', 'false_hits', 'evaluated_hits', 'misses',
           'correct_hit_precision', 'correct_hit_precision_denominator']


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell("""
import socket
def deny_network(*args, **kwargs):
    raise AssertionError('AP284 network forbidden')
socket.socket.connect = deny_network
socket.socket.connect_ex = deny_network
socket.create_connection = deny_network
socket.getaddrinfo = deny_network
try:
    socket.create_connection(('example.com', 443))
except AssertionError:
    pass
else:
    raise AssertionError('network guard inactive')
"""))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_fresh_kernel_and_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert any('image/png' in o.get('data', {}) for o in outputs)
        assert any('text/html' in o.get('data', {}) for o in outputs)
        text = json.dumps(outputs)
        for marker in ('not_reviewed', 'synthetic', 'lock_sha256', 'validation_sha256',
                       'holdout_sha256', 'content_sha256', 'correct_hit_precision_denominator'):
            assert marker in text
        expected, _ = helper.select_on_val(helper.build_fixture()[0])
        assert expected['lock_sha256'] in text


@pytest.fixture
def namespace(monkeypatch):
    calls = []
    original_select = helper.select_on_val
    original_replay = helper.replay_locked

    def select(validation):
        calls.append('select')
        assert calls == ['select']
        return original_select(validation)

    def replay(lock, holdout):
        assert ns['output_dir'].is_relative_to(BASE)
        assert json.loads((ns['output_dir'] / 'lock.json').read_text()) == lock
        calls.append('replay')
        return original_replay(lock, holdout)

    def forbidden(*args, **kwargs):
        pytest.fail('network forbidden')

    monkeypatch.setattr(helper, 'select_on_val', select)
    monkeypatch.setattr(helper, 'replay_locked', replay)
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket.socket, 'connect_ex', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_helper_parity_and_no_reselection(namespace):
    ns = namespace
    val, holdout = helper.build_fixture()
    # Use unpatched functions indirectly via cached results for metrics, and
    # pure manifest/digest for identity. Selection is called exactly once.
    assert ns['_calls'] == ['select', 'replay', 'replay']
    assert ns['lock']['validation_sha256'] == helper.digest(val)
    assert ns['lock']['validation_manifest'] == helper.manifest(val)
    assert ns['replay']['holdout_manifest'] == helper.manifest(holdout)
    assert ns['replay']['holdout_sha256'] == helper.digest(holdout)
    for frame, rows in ((ns['validation'], ns['cached']['validation_sweep']),
                        (ns['holdout_metrics'], ns['replay']['metrics'])):
        assert frame[METRICS].to_dict('records') == [{k: r[k] for k in METRICS} for r in rows]
        assert set(frame.review_status) == {'not_reviewed'}
    assert len(ns['validation']) == 6 and len(ns['holdout_metrics']) == 1
    assert ns['membership']['queries'].to_dict() == {'holdout': 6, 'val': 6}
    assert ns['membership']['groups'].to_dict() == {'holdout': 3, 'val': 3}
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0
        assert ax.get_xlabel() and 'denominator = 6' in ax.get_ylabel()
        assert ax.get_legend()
    assert (ns['output_dir'] / 'outcomes.png').stat().st_size > 1000
    assert 'not_reviewed' in (ns['output_dir'] / 'tables.html').read_text()


def test_holdout_mutation_never_changes_lock(namespace):
    ns = namespace
    assert ns['lock'] == ns['before']
    assert ns['lock_bytes'] == ns['lock_path'].read_bytes()
    assert ns['invariance']['original_correct_entry_hits'] != ns['invariance']['changed_correct_entry_hits']
    assert ns['counterfactual']['selected'] == ns['replay']['selected']
    assert ns['counterfactual']['lock_sha256'] == ns['replay']['lock_sha256']
    for field in ('id', 'group_id'):
        assert not set(ns['manifests'].query("split == 'val'")[field]) & set(
            ns['manifests'].query("split == 'holdout'")[field])
    assert ns['lock']['selected'] == {'theta': .95, 'require_same_numbers': True}
    row = ns['replay']['metrics'][0]
    assert row['correct_entry_hits'] == 2 and row['wrong_entry_hits'] == 1
    assert row['correct_hit_precision_denominator'] == 3
    assert row['correct_hit_precision'] == pytest.approx(2 / 3)


def test_saved_table_values_match_helper():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    expected_lock, sweep = helper.select_on_val(helper.build_fixture()[0])
    replay = helper.replay_locked(expected_lock, helper.build_fixture()[1])
    # HTML generated by pandas is deterministic for these non-timing fields.
    import pandas as pd
    expected_val = pd.DataFrame(sweep)[METRICS].assign(review_status='not_reviewed')
    expected_holdout = pd.DataFrame(replay['metrics'])[METRICS].assign(review_status='not_reviewed')
    html = [o['data']['text/html'] for c in nb.cells if c.cell_type == 'code'
            for o in c.outputs if 'text/html' in o.get('data', {})]
    assert expected_val._repr_html_() in html
    assert expected_holdout._repr_html_() in html


def test_lock_exclusive_creation_and_tamper_rejection(tmp_path):
    cached = helper.run_example(output_dir=tmp_path)
    before = (tmp_path / 'lock.json').read_bytes()
    with pytest.raises(FileExistsError):
        helper.run_example(output_dir=tmp_path)
    assert (tmp_path / 'lock.json').read_bytes() == before
    lock = deepcopy(cached['lock'])
    lock['selected']['theta'] = .9
    with pytest.raises(ValueError, match='integrity'):
        helper.replay_locked(lock, helper.build_fixture()[1])
