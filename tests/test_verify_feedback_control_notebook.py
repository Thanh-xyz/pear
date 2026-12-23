"""AP282: clean-kernel outputs, offline cached parity and trace selection."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from examples import verify_feedback_ablation_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/verify_feedback_control_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    return NotebookClient(nbformat.read(NOTEBOOK, 4), timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_and_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, 4)):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert any('image/png' in o.get('data', {}) for o in outputs)
        assert any('text/html' in o.get('data', {}) for o in outputs)
        for marker in ('fixture_sha256', 'scoring_sha256', 'not_reviewed', harness.LIMITATION):
            assert marker in json.dumps(outputs)
        # Provenance must be readable in full, not only in truncated DataFrame cells.
        streams = ''.join(o.get('text', '') for o in outputs if o.output_type == 'stream')
        for name, value in (('fixture_sha256', harness.fixed_fixture()),
                            ('scoring_sha256', harness.GOLD)):
            assert f'{name}: {harness.fixture_hash(value)}' in streams


@pytest.fixture
def namespace(monkeypatch):
    calls = []
    original = harness.run_example

    def spy(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail('AP282 forbids network and default clients')

    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.setattr('src.chains.chain._default_client_factory', forbidden)
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket, 'getaddrinfo', forbidden)
    monkeypatch.setattr(socket, 'create_connection', forbidden)
    monkeypatch.chdir(ROOT / 'notebooks')
    ns = {}
    for cell in nbformat.read(NOTEBOOK, 4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    ns['_calls'] = calls
    yield ns
    ns['plt'].close('all')


def test_parity_accounting_unknown_and_plot(namespace):
    ns = namespace
    assert ns['_calls'] == [1]
    assert ns['rows'].to_dict('records') == ns['cached']['rows']
    assert ns['runs'] == ns['cached']['runs']
    assert len(ns['rows']) == 12
    assert ns['fixture_sha256'] == harness.fixture_hash(harness.fixed_fixture())
    assert ns['scoring_sha256'] == harness.fixture_hash(harness.GOLD)
    for field in ('row_calls', 'result_calls', 'ledger_calls', 'trace_calls'):
        assert ns['totals'][field] == 52
    assert ns['totals']['input_tokens'] == 572
    assert ns['totals']['output_tokens'] == 364
    assert ns['totals']['thinking_tokens'] == 104
    assert ns['totals']['latency_s'] == 13
    assert ns['totals']['cost_usd'] is None
    unknown = ns['rows'][ns['rows']['id'] == 'unknown']
    assert len(unknown) == 4 and all(v is None for v in unknown['verify_passed'])
    stuck = ns['rows'][ns['rows']['id'] == 'stubborn']
    assert all(stuck['feedback_delivered']) and not any(stuck['correct'])
    assert not any(stuck['answer_changed'])
    assert sum(ns['rows']['correct']) == 2
    assert set(ns['summary']['n_runs']) == {3}
    ax = ns['ax']
    assert ax.get_ylim()[0] == 0
    assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
    assert len(ax.patches) == 16


def test_cached_filters_are_complete_isolated_and_never_call_chain(namespace):
    ns = namespace
    before = deepcopy(ns['cached'])
    all_calls = ns['filter_cached']()
    assert len(all_calls) == 52
    assert set(all_calls['review_status']) == {'not_reviewed'}
    for run in before['runs']:
        view = ns['filter_cached'](run['id'], run['config'], run['arm'])
        expected_steps = ['analyze', 'solve', 'verify']
        if run['id'] != 'unknown':
            expected_steps += ['solve', 'verify']
        assert list(view['step']) == expected_steps
        assert list(view['prompt']) == [c['prompt'] for c in run['ledger']]
        assert list(view['response']) == [c['response']['text'] for c in run['ledger']]
        assert list(view['attempt']) == [t['attempt'] for t in run['result']['traces']]
        assert [json.loads(v) for v in view['parsed_json']] == [t.get('parsed_json') for t in run['result']['traces']]
        view.loc[:, 'prompt'] = 'view-only mutation'
    for field in ('id', 'config', 'arm'):
        assert ns['filter_cached'](**{field: 'missing'}).empty
    assert ns['cached'] == before and ns['_calls'] == [1]
