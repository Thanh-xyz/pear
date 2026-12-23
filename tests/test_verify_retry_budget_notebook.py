"""AP283 clean-kernel outputs, paired presentation and offline contracts."""
from copy import deepcopy
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples import chain_retry_sweep_offline as sweep

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/verify_retry_budget_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_and_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        codes = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in codes)
        outputs = [o for c in codes for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert any('image/png' in o.get('data', {}) for o in outputs)
        assert any('text/html' in o.get('data', {}) for o in outputs)
        for marker in ('fixture_sha256', 'scoring_sha256', 'not_reviewed', sweep.LIMITATION):
            assert marker in json.dumps(outputs)


@pytest.fixture
def namespace(monkeypatch):
    calls = []
    original = sweep.run_example
    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)
    monkeypatch.setattr(sweep, 'run_example', spy)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_parity_deltas_nulls_exports_and_axes(namespace):
    ns = namespace
    assert ns['_calls'] == [1]
    expected = sweep.run_example()
    assert ns['cached'] == expected
    assert ns['rows'].to_dict('records') == expected['rows']
    assert ns['summary'].to_dict('records') == expected['summaries']
    assert ns['prefix_checks'] == 28
    assert len(ns['rows']) == 42 and len(ns['paired']) == 28
    for r in ns['paired'].to_dict('records'):
        pair = [next(x for x in expected['rows'] if (x['id'], x['config'], x['budget']) ==
                     (r['id'], r['config'], b)) for b in (r['from_budget'], r['to_budget'])]
        for metric in ('correct', 'verify_loops', 'total_calls', 'cost_usd', 'latency_s'):
            a, b = [x[metric] for x in pair]
            target = None if a is None or b is None else float(b) - float(a)
            assert r['delta_' + metric] == target
        if r['id'] == 'stubborn':
            assert r['delta_correct'] == 0 and r['delta_total_calls'] == 2
    for s in ns['summary'].to_dict('records'):
        assert s['cost_usd'] is None and s['latency_s'] is None
        assert (s['n'], s['scored'], s['latency_known']) == (7, 5, 5)
    for ax in ns['axes'].flat:
        assert ax.get_ylim()[0] == 0
        assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    artifact = ns['artifact']
    assert artifact.is_relative_to(ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP283')
    assert (artifact / 'retry_budget.png').read_bytes().startswith(b'\x89PNG')
    for name in ('rows', 'summary', 'paired'):
        assert '<table' in (artifact / (name + '.html')).read_text()
        assert len(json.loads((artifact / (name + '.json')).read_text())) == len(ns[name])
    assert json.loads((artifact / 'summary.json').read_text())[0]['cost_usd'] is None
    before = deepcopy(ns['cached'])
    assert set(ns['filter_cached']()['review_status']) == {'not_reviewed'}
    assert ns['filter_cached']('absent').empty
    view = ns['filter_cached']('stubborn', 'C2', 2)
    view.loc[:, 'correct'] = True
    # One notebook call plus the explicit reference invocation above; filters
    # and table/figure exports must not invoke the harness again.
    assert ns['cached'] == before and ns['_calls'] == [1, 1]


@pytest.mark.parametrize('target', ['socket.socket.connect', 'socket.getaddrinfo',
                                   'socket.create_connection',
                                   'src.chains.chain._default_client_factory'])
def test_notebook_guard_in_kernel_code(monkeypatch, target):
    from unittest.mock import patch
    def attempt(*args, **kwargs):
        import socket
        import src.chains.chain as chain
        if target.endswith('.connect'):
            with socket.socket() as sock:
                sock.connect(('127.0.0.1', 1))
        elif target.endswith('getaddrinfo'):
            socket.getaddrinfo('localhost', 1)
        elif target.endswith('create_connection'):
            socket.create_connection(('127.0.0.1', 1))
        else:
            chain._default_client_factory('pro')
    bootstrap = next(c.source for c in nbformat.read(NOTEBOOK, as_version=4).cells
                     if c.cell_type == 'code')
    with patch.object(sweep, 'run_example', attempt):
        with pytest.raises(RuntimeError, match='AP283 offline guard'):
            exec(compile(bootstrap, str(NOTEBOOK), 'exec'), {})


def test_presentation_allows_decreasing_correctness(namespace):
    ns = namespace
    table = ns['rows'].copy(deep=True)
    mask = (table['id'] == 'repair') & (table['config'] == 'C2')
    table.loc[mask & (table['budget'] == 0), 'correct'] = True
    table.loc[mask & (table['budget'] != 0), 'correct'] = False
    delta = ns['paired_deltas'](table)
    assert delta.loc[(delta['id'] == 'repair') & (delta['config'] == 'C2') &
                     (delta['from_budget'] == 0), 'delta_correct'].item() == -1
