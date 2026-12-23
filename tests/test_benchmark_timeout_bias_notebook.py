"""AP309: real clean-kernel execution plus shared-harness/edge-view regression."""
import copy
import hashlib
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples.benchmark_timeout_bias_offline import summarize_fixture, synthetic_fixture

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/benchmark_timeout_bias_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    # Kernel messaging exists before guard installation. Deny outbound IP sockets,
    # DNS, and HTTP convenience entrypoints inside the child kernel itself.
    guard = nbformat.v4.new_code_cell('''import socket, urllib.request
def deny_network(*args, **kwargs):
    raise AssertionError("AP309 forbids network")
socket.socket.connect = deny_network
socket.socket.connect_ex = deny_network
socket.create_connection = deny_network
socket.getaddrinfo = deny_network
urllib.request.urlopen = deny_network
''')
    nb.cells.insert(0, guard)
    NotebookClient(nb, timeout=120, kernel_name='python3',
                   resources={'metadata': {'path': str(ROOT)}}).execute()
    return nb


@pytest.fixture(scope='module')
def view():
    # Same cells in-process expose tables/functions for exact assertions;
    # NotebookClient above independently verifies actual fresh-kernel Run All.
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    ns = {'__name__': '__main__'}
    def denied(*args, **kwargs):
        raise AssertionError('AP309 forbids network')
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(socket.socket, 'connect', denied)
        patch.setattr(socket, 'create_connection', denied)
        patch.setattr(socket, 'getaddrinfo', denied)
        patch.setattr(plt, 'show', lambda: None)
        for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    yield ns
    plt.close('all')


def test_clean_kernel_run_all_and_outputs(executed):
    code = [c for c in executed.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in code)
    assert not [o for c in code for o in c.outputs if o.output_type == 'error']
    images = [o.data['image/png'] for c in code for o in c.outputs
              if o.output_type == 'display_data' and 'image/png' in o.data]
    assert len(images) == 1
    assert len(images[0]) > 10000
    text = '\n'.join(str(o) for c in code for o in c.outputs)
    expected_hash = hashlib.sha256(json.dumps(synthetic_fixture(), sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    assert expected_hash in text
    assert 'SYNTHETIC' in text and '1000' in text


def test_exact_harness_and_misleading_ranking(view):
    pd.testing.assert_frame_equal(view['summary'],
        pd.DataFrame(summarize_fixture(synthetic_fixture())['summaries']))
    table = view['summary'].set_index('config_name')
    fast, reliable = table.loc['timeout_heavy'], table.loc['reliable']
    for q, a, b in [('50', 15, 150), ('95', 19.5, 195)]:
        assert fast[f'success_only_p{q}_ms'] == pytest.approx(a)
        assert reliable[f'success_only_p{q}_ms'] == pytest.approx(b)
        assert fast[f'observed_attempt_elapsed_p{q}_ms'] > reliable[f'observed_attempt_elapsed_p{q}_ms']


def test_coverage_correctness_and_cost_unknown(view):
    coverage = view['coverage'].set_index('config_name')
    assert coverage['elapsed_known / attempts'].tolist() == ['7/8', '7/8']
    assert coverage.loc['timeout_heavy', 'cost_known / attempts'] == '4/8'
    assert coverage.loc['reliable', 'cost_known / attempts'] == '8/8'
    assert coverage.loc['timeout_heavy', 'success_elapsed_known / successes'] == '2/3'
    assert pd.isna(coverage.loc['timeout_heavy', 'total_cost_usd'])
    failures = view['records'].query("transport_status != 'success'")
    assert failures.correct.isna().all()
    assert view['records'].review_status.eq('not_reviewed').all()


def test_filters_empty_and_no_success(view):
    fn = view['filtered_summary']
    selected = fn(['timeout_heavy'], ['timeout']).iloc[0]
    assert selected.n_attempted == selected.n_timeout == 4
    assert selected.n_completed == selected.n_correctness_known == 0
    assert pd.isna(selected.success_only_p50_ms)
    assert pd.isna(selected.success_only_p95_ms)
    assert pd.isna(selected.accuracy_graded_completed)
    assert pd.isna(selected.total_cost_usd)
    assert fn([], None).empty and fn(None, []).empty
    assert fn(['nonexistent'], None).empty
    before = copy.deepcopy(view['fixture'])
    fn(['reliable'], ['transport_error'])
    assert view['fixture'] == before


def test_all_timeout_and_all_missing_views(view):
    source = synthetic_fixture()
    for row in source['records']:
        row.update(transport_status='timeout', correct=None, elapsed_ms=None, cost_usd=None)
    table = view['filtered_summary'](source=source)
    assert table.n_completed.eq(0).all()
    assert table.n_attempted.eq(8).all()
    assert table[view['latency_columns']].isna().all().all()
    assert table.accuracy_graded_completed.isna().all()
    assert table.known_cost_subtotal_usd.isna().all()


def test_figure_semantics(view):
    assert len(view['axes']) == 2
    for ax, q in zip(view['axes'], ('50', '95')):
        assert ax.get_ylabel() == f'p{q} elapsed (ms)'
        assert ax.get_ylim()[0] == 0
        assert ax.get_legend() is not None
        assert all('n=' in tick.get_text() for tick in ax.get_xticklabels())
