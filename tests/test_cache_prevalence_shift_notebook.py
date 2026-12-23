"""AP302: execute all cells with socket/DNS denied, compare harness and saved outputs."""
from copy import deepcopy
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import pandas as pd
import pytest

from examples import cache_prevalence_shift_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/cache_prevalence_shift_offline.ipynb'


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    guard = nbformat.v4.new_code_cell(
        "import socket\n"
        "def denied(*a, **kw):\n    raise AssertionError('network forbidden')\n"
        "socket.socket.connect = denied\n"
        "socket.socket.connect_ex = denied\n"
        "socket.create_connection = denied\n"
        "socket.getaddrinfo = denied\n"
    )
    nb.cells.insert(0, guard)
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def payload(nb):
    return next(o['data']['application/json'] for c in nb.cells
                for o in c.get('outputs', [])
                if 'audit_payload' in c.source and 'rows' in o.get('data', {}).get('application/json', {}))


def test_clean_offline_execution_and_saved_parity(executed, monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    reference = harness.run_example()
    saved = nbformat.read(NOTEBOOK, as_version=4)
    assert payload(saved) == payload(executed)
    actual = payload(executed)
    for key in ('rows', 'conditional_rates', 'replication_checks'):
        assert actual[key] == reference[key]
    for key in ('fixture_sha256', 'corpus_sha256', 'lookup_sha256', 'theta'):
        assert actual['provenance'][key] == reference[key]
    assert actual['provenance']['review_status'] == 'not_reviewed'
    assert actual['no_hits']['correct_entry_precision'] is None
    assert actual['no_hits']['expected_hits_per_request'] == 0
    assert actual['missing_observations']['status'].startswith('undefined')
    rows = pd.DataFrame(actual['rows'])
    assert rows.loc[2, 'correct_entry_precision'] == pytest.approx(.2)
    assert rows.loc[4, 'correct_entry_precision'] == pytest.approx(3 / 7)
    assert all(r == reference['conditional_rates'] for r in rows.conditional_rates)
    for nb in (saved, executed):
        code = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in code)
        outputs = [o for c in code for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)


def test_display_tables_and_plot_semantics(monkeypatch):
    import matplotlib
    matplotlib.use('Agg')
    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    nb = nbformat.read(NOTEBOOK, as_version=4)
    ns = {}
    for cell in nb.cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    table = ns['projection']
    assert (ns['conditional'].observed_pair_queries == 2).all()
    assert (ns['conditional'].observed_hits == 1).all()
    assert (table.hypothetical_requests == 100).all()
    assert table.expected_total_hits_per_100_requests.tolist() == pytest.approx(
        (table.expected_hits_per_request * 100).tolist())
    assert table.coverage_per_request.tolist() == table.expected_hits_per_request.tolist()
    assert table.correct_entry_precision.tolist() == pytest.approx(
        (table.expected_correct_hits_per_100_requests / table.expected_total_hits_per_100_requests).tolist())
    assert ns['report'] == ns['report_before']
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0
        assert 'fraction of requests' in ax.get_xlabel()
        assert '[0–1]' in ax.get_ylabel()
        assert ax.get_legend() is not None
    ns['plt'].close('all')
