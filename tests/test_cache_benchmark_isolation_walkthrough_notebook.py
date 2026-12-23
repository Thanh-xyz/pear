from copy import deepcopy
from hashlib import sha256
from pathlib import Path

import nbformat
from nbclient import NotebookClient
import pytest

from notebooks.cache_benchmark_isolation_view import collect, tables, verify

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_benchmark_isolation_walkthrough_offline.ipynb'


@pytest.mark.parametrize('mutation', ['labels', 'backend_calls', 'denominator'])
def test_negative_controls(mutation):
    result, obs = collect()
    result = deepcopy(result)
    if mutation == 'labels':
        for run in result['runs']:
            run['schedule'] = {'cold-start': 'warm-start', 'warm-start': 'cold-start'}[run['schedule']]
    elif mutation == 'backend_calls':
        result['runs'][0]['actual_generate_calls'] += 1
    else:
        result['runs'][0]['evaluation']['requests'] += 1
    with pytest.raises(AssertionError):
        verify(result, obs)


def test_clean_kernel_network_denied_displays_and_provenance():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    guard = nbformat.v4.new_code_cell('''import socket
def denied(*args, **kwargs):
    raise AssertionError("AP690 test forbids network")
for name in ('connect', 'connect_ex', 'sendto', 'sendmsg'):
    setattr(socket.socket, name, denied)
for name in ('create_connection', 'getaddrinfo', 'gethostbyname', 'gethostbyname_ex'):
    setattr(socket, name, denied)
''')
    nb.cells.insert(0, guard)
    # Capture the actual objects sent to notebook display, not marker strings.
    index = next(i for i, c in enumerate(nb.cells) if c.cell_type == 'code' and 'from IPython.display import display' in c.source)
    nb.cells[index].source = nb.cells[index].source.replace(
        'from IPython.display import display',
        'from IPython.display import display as original_display\n'
        'displayed = []\n'
        'def display(value):\n'
        '    displayed.append(value.copy(deep=True))\n'
        '    original_display(value)')
    nb.cells.append(nbformat.v4.new_code_cell('''
import pandas as pd
from hashlib import sha256
assert len(displayed) == 4
for shown, expected in zip(displayed, [provenance_table, states, ledger, summary]):
    pd.testing.assert_frame_equal(shown, expected)
assert len(states) == 8 and len(ledger) == 44 and len(summary) == 8
assert summary.evaluation_requests.eq(5).all()
assert summary.warmup_requests.sum() == 4
assert summary.evaluation_backend_calls.sum() == 30
assert summary.all_backend_calls.sum() == 34
assert summary.measured_latency_ms.isna().all() and summary.real_cost_usd.isna().all()
for row in provenance_table.iloc[:-1].itertuples():
    assert row.sha256 == sha256((ROOT / row.path).read_bytes()).hexdigest()
assert provenance_table.iloc[-1].sha256 == result['fixture_sha256']
'''))
    executed = NotebookClient(nb, timeout=120, kernel_name='python3',
                              resources={'metadata': {'path': str(ROOT)}}).execute()
    outputs = [o for c in executed.cells if c.cell_type == 'code' for o in c.outputs]
    html = [o.data['text/html'] for o in outputs if o.output_type == 'display_data' and 'text/html' in o.data]
    assert len(html) == 4
    for table, columns in zip(html, [
        ['path', 'sha256'], ['initial_cache_size', 'final_hits', 'initial_store_requests'],
        ['phase', 'fixture_id', 'generate_calls'],
        ['evaluation_requests', 'evaluation_hit_rate', 'all_backend_calls']]):
        assert '<table' in table and all(column in table for column in columns)
    assert not any(o.output_type == 'error' for o in outputs)


def test_observed_counters_and_denominators():
    result, observations = collect()
    states, ledger, summary = tables(result, observations)
    assert states.initial_hits.eq(0).all() and states.initial_misses.eq(0).all()
    assert len(ledger[ledger.phase == 'evaluation']) == summary.evaluation_requests.sum() == 40
    assert len(ledger[ledger.phase == 'warmup']) == summary.warmup_requests.sum() == 4
