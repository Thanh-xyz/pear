"""AP408: notebook ledger parity, fresh kernel, warm reads and saved outputs."""
import json
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from examples import cache_stampede_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_stampede_accounting_offline.ipynb'


@pytest.fixture(params=[2, 4])
def namespace(request, monkeypatch, tmp_path):
    monkeypatch.chdir(ROOT / 'notebooks')
    original = harness.run_replay
    calls = []

    def replay(**kwargs):
        calls.append(kwargs)
        return original(root=tmp_path, **kwargs)

    monkeypatch.setattr(harness, 'run_replay', replay)
    ns = {'get_ipython': lambda: None, 'display': lambda *args: None}
    # Import in the notebook supplies display; suppressing output is not correctness.
    with harness.offline_only():
        for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
            if cell.cell_type == 'code':
                source = cell.source.replace('REQUEST_COUNT = 3', f'REQUEST_COUNT = {request.param}')
                exec(compile(source, str(NOTEBOOK), 'exec'), ns)
    assert calls == [{'request_count': request.param}]
    assert list(tmp_path.iterdir()) == []
    yield ns
    ns['plt'].close('all')


def test_request_call_cost_reconciliation(namespace):
    ns = namespace
    n = ns['REQUEST_COUNT']
    ledger = ns['request_ledger']
    assert not ledger.duplicated(['schedule', 'request_id']).any()
    assert len(ledger) == 2 * (n + 1)
    assert set(ledger.review_status) == {'not_reviewed'}
    for name, expected_calls, expected_hits, expected_cost in (
        ('sequential', 1, n, .01), ('concurrent', n, 1, n * (n + 1) / 200)
    ):
        row = ns['summary'].set_index('schedule').loc[name]
        assert row.generate_calls == row.cache_misses == expected_calls
        assert row.cache_hits == expected_hits
        assert row.requests == row.hit_rate_denominator == row.persisted_requests == n + 1
        assert row.cache_hit_rate == expected_hits / (n + 1)
        assert row.initial_cache_entries == 0 and row.final_cache_entries == 1
        assert row.unknown_cost_requests == 0
        for field in ('call_cost_usd', 'response_cost_usd', 'persisted_cost_usd', 'stats_cost_usd'):
            assert row[field] == pytest.approx(expected_cost)
        actual_calls = ledger[ledger.schedule.eq(name)].set_index('request_id')
        for call in ns['replay']['runs'][name]['generate_log']:
            assert actual_calls.loc[call['request_id'], 'generate_calls'] == 1
            assert actual_calls.loc[call['request_id'], 'response_cost_usd'] == call['cost_usd']
    warm = ledger[ledger.phase.eq('warm_after_publish')]
    assert len(warm) == 2 and warm.cache_hit.all()
    assert warm.generate_calls.sum() == warm.response_cost_usd.sum() == 0
    assert ns['barrier_snapshot'].iloc[0].to_dict() == dict(
        schedule='concurrent', cache_entries=0, misses=n, generate_calls=n, store_requests=0)
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0
        assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
        assert all('requests/schedule' in t.get_text() for t in ax.get_legend().get_texts())


def _accounting(nb):
    for cell in nb.cells:
        for output in cell.get('outputs', []):
            for line in output.get('text', '').splitlines():
                if line.startswith('AP408_ACCOUNTING='):
                    return json.loads(line.split('=', 1)[1])
    raise AssertionError('Missing executed accounting payload')


def test_fresh_kernel_saved_outputs_and_harness_parity(tmp_path):
    original_bytes = NOTEBOOK.read_bytes()
    saved = nbformat.read(NOTEBOOK, as_version=4)
    fresh = nbformat.read(NOTEBOOK, as_version=4)
    fresh.cells.insert(0, nbformat.v4.new_code_cell(
        f"import tempfile; tempfile.tempdir = {str(tmp_path)!r}"))
    fresh = NotebookClient(fresh, timeout=120,
                           kernel_name='python3',
                           resources={'metadata': {'path': str(ROOT)}}).execute()
    assert NOTEBOOK.read_bytes() == original_bytes
    assert _accounting(fresh) == _accounting(saved)
    for nb in (saved, fresh):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert sum('text/html' in o.get('data', {}) for o in outputs) == 5
    measured = _accounting(fresh)
    expected = harness.run_replay(root=tmp_path, request_count=measured['request_count'])
    for row in measured['summary']:
        run = expected['runs'][row['schedule']]
        assert row['generate_calls'] == run['generate_calls']
        assert row['stats_cost_usd'] == run['stats']['total_cost_usd']
        assert row['cache_hit_rate'] == run['stats']['cache_hit_rate']


def test_notebook_imports_harness_without_synchronization_copy():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    assert 'from examples.cache_stampede_offline import run_replay' in code
    for forbidden in ('Barrier(', 'Event(', 'ThreadPoolExecutor(', 'sleep(', 'ProxyPipeline('):
        assert forbidden not in code
