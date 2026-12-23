"""AP256: cached UI parity, offline replay and clean-kernel saved outputs."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/82_self_verify_confusion_offline.ipynb'


@pytest.fixture(scope='module')
def kernel():
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def check_outputs(nb):
    cells = [c for c in nb.cells if c.cell_type == 'code']
    outputs = [o for c in cells for o in c.outputs]
    assert all(c.execution_count is not None for c in cells)
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert any('text/html' in o.get('data', {}) for o in outputs)
    text = json.dumps(outputs)
    assert all(k in text for k in ('fixture_sha256', 'execution_sha256',
                                   'oracle_sha256', 'not_reviewed'))
    assert '"cost_usd": null' in text.replace('\\"', '"')


def test_clean_kernel_and_saved_outputs(kernel):
    check_outputs(kernel)
    check_outputs(nbformat.read(NOTEBOOK, as_version=4))


@pytest.fixture
def namespace(monkeypatch):
    import examples.self_verify_confusion_offline as helper
    original = helper.run_example
    calls = []

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    def blocked(*args, **kwargs):
        raise AssertionError('network forbidden during in-process replay')

    monkeypatch.setattr(helper, 'run_example', spy)
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    monkeypatch.setattr(socket.socket, 'connect', blocked)
    monkeypatch.setattr(socket.socket, 'connect_ex', blocked)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    ns['_oracle'] = original()
    return ns


def test_display_parity_and_unknown(namespace):
    ns = namespace
    diag = ns['_oracle']['diagnostics']
    assert ns['cached'] == ns['_oracle']
    for name, key in [('matrix', 'matrix'), ('denominators', 'denominators'),
                      ('events', 'verification_events'), ('finals', 'final_rows')]:
        frame = ns[name].drop(columns=['review_status'], errors='ignore')
        assert frame.to_dict('records') == diag[key]
    assert ns['accounting'].set_index('tier')[['generate', 'verify']].to_dict('index') == diag['call_counts']
    assert ns['trace'].latency_s.sum() == diag['cumulative_synthetic_latency_s'] == 48
    assert ns['finals'].cost_usd.map(lambda x: x is None).all()
    assert diag['cost_usd'] is None and diag['usage'] is None
    assert ns['events'].query('correctness == "unknown"').id.tolist() == ['empty_positive', 'unknown_accepted']
    assert ns['finals'].query('correctness == "unknown"').id.tolist() == ['unknown_accepted', 'pro_unknown']
    for frame in [ns['events'], ns['finals'], ns['trace']]:
        assert set(frame.review_status) == {'not_reviewed'}
    assert ns['hashes'] == {k: ns['_oracle'][k] for k in ns['hashes']}
    assert len(ns['trace']) == 30


@pytest.mark.parametrize('filters,expected', [
    ({'tier': 'local', 'verdict': 'yes', 'correctness': 'incorrect'}, {'false_accept'}),
    ({'tier': 'flash', 'verdict': 'yes', 'correctness': 'incorrect'}, {'false_reject_harm'}),
    ({'correctness': 'unknown'}, {'empty_positive', 'unknown_accepted'}),
    ({'tier': 'pro'}, set()),
    ({'verdict': ''}, set()),
    ({'correctness': 'absent'}, set()),
])
def test_cached_filter_no_replay_or_mutation(namespace, filters, expected):
    ns = namespace
    cached = deepcopy(ns['cached'])
    events = ns['events'].copy(deep=True)
    chosen = ns['filter_cached'](ns['events'], **filters)
    assert set(chosen.id) == expected
    chosen['review_status'] = 'view-only'
    assert ns['cached'] == cached
    pd.testing.assert_frame_equal(ns['events'], events)
    assert len(ns['_calls']) == 1
