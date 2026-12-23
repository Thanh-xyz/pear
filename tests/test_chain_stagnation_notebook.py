"""Offline execution and UI regression checks for AP246."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/76_chain_stagnation_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    import nbformat
    from nbclient import NotebookClient
    nb = nbformat.read(NOTEBOOK, as_version=4)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_outputs_and_figure(executed):
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert any('image/png' in o.get('data', {}) for o in outputs)
    assert any('text/html' in o.get('data', {}) for o in outputs)
    text = json.dumps(outputs)
    assert 'fixture_sha256' in text and 'not_reviewed' in text
    assert all(c.execution_count is not None for c in executed.cells if c.cell_type == 'code')


@pytest.fixture
def namespace(monkeypatch):
    # In-process replay blocks networking and spies on helper calls. No live client exists.
    import eval.chain_stagnation as helper
    calls = []
    original = helper.summarize_chain_stagnation

    def spy(records):
        calls.append(1)
        return original(records)

    def blocked(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(helper, 'summarize_chain_stagnation', spy)
    monkeypatch.setattr(socket, 'create_connection', blocked)
    monkeypatch.setattr(socket, 'getaddrinfo', blocked)
    monkeypatch.chdir(ROOT / 'notebooks')
    nb = json.loads(NOTEBOOK.read_text())
    ns = {'get_ipython': lambda: None}
    for cell in nb['cells']:
        if cell['cell_type'] == 'code':
            exec(compile(''.join(cell['source']), str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    return ns


def test_oracle_and_coverage(namespace):
    ns = namespace
    assert ns['summary']['n_records'] == 7
    assert ns['summary']['n_findings'] == 2
    assert ns['summary']['n_records_with_findings'] == 2
    assert ns['summary']['n_observed_solve'] == 13
    assert ns['summary']['n_solve_slots'] == 16
    assert all(isinstance(i, str) for i in ns['trajectory']['id'])
    assert set(ns['trajectory']['review_status']) == {'not_reviewed'}
    assert len(ns['fixture_sha256']) == 64
    assert ns['finding_table']['kind'].value_counts().to_dict() == {
        'consecutive_repeat': 1, 'return_to_earlier': 1}


@pytest.mark.parametrize('filters,ids', [
    ({'split': 'test'}, {'whitespace', 'malformed'}),
    ({'config': 'C2-mix', 'mode': 'full'}, {'failed'}),
    ({'mode': ''}, set()),
    ({'finding_kind': 'consecutive_repeat'}, {'repeat'}),
    ({'finding_kind': 'return_to_earlier'}, {'return'}),
    ({'split': 'val', 'finding_kind': 'return_to_earlier'}, {'return'}),
    ({'split': 'absent'}, set()),
])
def test_filters_are_cached_and_nonmutating(namespace, filters, ids):
    ns = namespace
    before = deepcopy(ns['records'])
    cached = deepcopy(ns['cached'])
    frame = ns['trajectory'].copy(deep=True)
    selected = ns['filter_cached'](ns['trajectory'], **filters)
    assert set(selected['id']) == ids
    selected['review_status'] = 'modified-view-only'
    assert ns['records'] == before and ns['cached'] == cached
    assert ns['trajectory'].equals(frame)
    assert len(ns['_calls']) == 1
