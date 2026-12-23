"""AP269 cached UI: offline replay, provenance, accounting and saved outputs."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from examples import analyze_plan_control_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/95_analyze_plan_control_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    return NotebookClient(nbformat.read(NOTEBOOK, as_version=4), timeout=120,
                          kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_and_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, as_version=4)):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert any('image/png' in o.get('data', {}) for o in outputs)
        assert any('text/html' in o.get('data', {}) for o in outputs)
        text = json.dumps(outputs)
        for marker in ('fixture_sha256', 'scoring_sha256', 'not_reviewed', harness.LIMITATION):
            assert marker in text


@pytest.fixture
def namespace(monkeypatch):
    calls = []
    original = harness.run_example

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail('network/default client forbidden')

    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.setattr('src.chains.chain._default_client_factory', forbidden)
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_helper_parity_accounting_and_nulls(namespace):
    ns = namespace
    cached = ns['cached']
    assert ns['_calls'] == [1]
    assert ns['rows'].to_dict('records') == cached['rows']
    assert ns['paired_rows'].to_dict('records') == cached['paired_rows']
    assert ns['runs'] == cached['runs']
    assert len(ns['rows']) == 24 and len(ns['paired_rows']) == 8
    assert cached['fixture_sha256'] == harness.digest(harness.fixed_fixture())
    assert cached['scoring_sha256'] == harness.digest(harness.GOLD)
    assert set(ns['rows']['condition']) == set(harness.CONDITIONS)
    assert set(ns['rows']['config']) == set(harness.CONFIGS)
    for key in ('row_calls', 'result_calls', 'ledger_calls', 'trace_calls'):
        assert ns['totals'][key] == 120
    assert ns['totals']['input_tokens'] == 1320
    assert ns['totals']['output_tokens'] == 840
    for metric in ('thinking_tokens', 'cost_usd', 'latency_s'):
        assert ns['totals'][metric] is None
        assert all(value is None for value in ns['accounting'][metric])
    assert set(ns['summary']['n_runs']) == {4}
    ax = ns['ax']
    assert ax.get_ylim()[0] == 0
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()


def test_filters_are_cached_isolated_and_complete(namespace):
    ns = namespace
    before = deepcopy(ns['cached'])
    all_calls = ns['filter_cached']()
    assert len(all_calls) == 120
    assert set(all_calls['review_status']) == {'not_reviewed'}
    for case in ns['cached']['fixture']['cases']:
        for config in harness.CONFIGS:
            for condition in harness.CONDITIONS:
                view = ns['filter_cached'](case['id'], config, condition)
                assert list(view['step']) == ['analyze', 'solve', 'verify', 'solve', 'verify']
                expected = next(r for r in before['runs'] if
                                (r['id'], r['config'], r['condition']) ==
                                (case['id'], config, condition))
                assert list(view['prompt']) == [c['prompt'] for c in expected['ledger']]
                assert list(view['response']) == [c['response']['text'] for c in expected['ledger']]
                view.loc[:, 'prompt'] = 'view-only mutation'
    for filters in ({'id': 'missing'}, {'config': 'missing'}, {'condition': 'missing'}):
        assert ns['filter_cached'](**filters).empty
    assert ns['cached'] == before
    assert ns['_calls'] == [1]
