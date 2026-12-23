"""AP308 clean-kernel paired UI and independent offline ledger checks."""
from copy import deepcopy
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pytest

from examples import chain_mix_policy_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/chain_mix_policy_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    return NotebookClient(nbformat.read(NOTEBOOK, 4), timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_kernel_and_saved_outputs(executed):
    for nb in (executed, nbformat.read(NOTEBOOK, 4)):
        nbformat.validate(nb)
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)
        text = json.dumps(outputs)
        for marker in (harness.fixture_hash(harness.fixed_fixture()), 'unknown',
                       'not_reviewed', 'mix_not_cheaper', harness.LIMITATION):
            assert marker in text


@pytest.fixture
def namespace(monkeypatch):
    calls = []
    original = harness.run_example

    def spy():
        calls.append(1)
        return original()

    def forbidden(*args, **kwargs):
        pytest.fail('AP308 must not call network/default clients')

    monkeypatch.setattr(harness, 'run_example', spy)
    monkeypatch.setattr('src.chains.chain._default_client_factory', forbidden)
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    monkeypatch.setattr(socket.socket, 'connect_ex', forbidden)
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


def test_shared_harness_pairing_and_unknown(namespace):
    ns = namespace
    assert ns['_calls'] == [1]
    assert ns['paired'].to_dict('records') == ns['cached']['paired']
    assert len(ns['paired']) == 5 and len(ns['rows']) == 10 and len(ns['ledger']) == 46
    assert set(ns['ledger']['review_status']) == {'not_reviewed'}
    missing = ns['filter_pairs']('missing_telemetry').iloc[0]
    for config in ('C2', 'C2-mix'):
        for metric in ('cost_usd', 'latency_s'):
            assert missing[config + '_' + metric] is None
            assert missing[config + '_' + metric + '_unknown_calls'] == 1
    assert set(ns['summary']['cost_known_n']) == {4}
    assert set(ns['summary']['latency_unknown_n']) == {1}
    counter = ns['counterexample']
    assert counter['mix_minus_c2_cost_usd'] == pytest.approx(.04)
    assert counter['C2-mix_verify_passed'] and not counter['C2-mix_correct']
    assert ns['filter_pairs']('retry_exhausted').iloc[0]['C2_correct'] is True
    for run in ns['cached']['runs']:
        case = next(c for c in harness.fixed_fixture()['cases'] if c['id'] == run['id'])
        row = next(r for r in ns['cached']['rows'] if (r['id'], r['config']) == (run['id'], run['config']))
        assert row['correct'] == (run['result']['final_text'] == 'Đáp án: ' + case['gold'])


def test_independent_ledger_totals_and_wiring(namespace):
    ns = namespace
    for run in ns['cached']['runs']:
        view = ns['filter_cached'](run['id'], run['config'])
        assert len(view) == run['result']['total_calls']
        for call, trace in zip(run['ledger'], run['result']['traces']):
            tier = 'pro' if run['config'] == 'C2' or call['step'] == 'solve' else 'flash'
            assert call['actual_tier'] == trace['tier'] == tier
            assert (call['step'], call['attempt']) == (trace['step'], trace['attempt'])
        for metric in ('cost_usd', 'latency_s'):
            values = [c['response'].get(metric) for c in run['ledger']]
            if any(v is None for v in values):
                assert run['result'][metric] is None
            else:
                assert run['result'][metric] == pytest.approx(sum(values))
    run = next(r for r in ns['cached']['runs'] if (r['id'], r['config']) == ('mix_not_cheaper', 'C2-mix'))
    assert sum(c['response']['cost_usd'] for c in run['ledger']) == pytest.approx(.34)


def test_cached_filters_and_plot_contract(namespace, monkeypatch):
    ns = namespace
    before = deepcopy(ns['cached'])
    monkeypatch.setattr(harness, 'run_example', lambda: pytest.fail('Filtering reran harness'))
    for run in before['runs']:
        view = ns['filter_cached'](run['id'], run['config'])
        assert list(view['response']) == [c['response']['text'] for c in run['ledger']]
        view.loc[:, 'response'] = 'mutated view'
        assert len(ns['filter_pairs'](run['id'])) == 1
    assert ns['filter_cached']('absent').empty
    assert ns['filter_cached'](config='C1').empty
    assert ns['filter_pairs']('absent').empty
    assert ns['cached'] == before and ns['_calls'] == [1]
    assert len(ns['axes'][0].patches) == 4  # fifth ID is unknown, not zero
    assert any(t.get_text() == 'unknown' for t in ns['axes'][0].texts)
    assert ns['axes'][1].get_ylim()[0] == 0
    for ax in ns['axes']:
        assert 'Synthetic' in ax.get_title()
        assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
