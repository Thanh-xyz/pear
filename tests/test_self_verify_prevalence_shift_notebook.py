"""AP375: offline clean-kernel replay, AP327 parity and figure semantics."""
from pathlib import Path
import socket
import sys

import nbformat
from nbclient import NotebookClient
import pytest

from examples.self_verify_prevalence_shift_offline import run_example

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/self_verify_prevalence_shift_offline.ipynb'


def payload(nb):
    return next(o['data']['application/json'] for c in nb.cells
                for o in c.get('outputs', [])
                if 'application/json' in o.get('data', {}))


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        "import socket, sys\n"
        "def denied(*a, **kw):\n    raise AssertionError('network forbidden')\n"
        "socket.socket.connect = denied\nsocket.socket.connect_ex = denied\n"
        "socket.create_connection = denied\nsocket.getaddrinfo = denied\n"))
    nb.cells.append(nbformat.v4.new_code_cell(
        "assert not ({'torch', 'transformers', 'sentence_transformers', 'ollama'} & set(sys.modules))"))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_clean_execution_saved_parity_and_harness(executed):
    saved = nbformat.read(NOTEBOOK, as_version=4)
    actual = payload(executed)
    assert actual == payload(saved)
    reference = run_example()
    assert actual['baseline'] == reference['baseline']
    assert actual['scenarios'] == reference['scenarios']
    assert actual['provenance']['review_status'] == 'not_reviewed'
    assert actual['provenance']['seed'] is None
    assert actual['usage'] is actual['cost_usd'] is None
    for key in ('fixture_sha256', 'execution_sha256', 'oracle_sha256'):
        assert actual['provenance'][key] == reference[key]
    import hashlib
    for path, expected in actual['provenance']['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected
    for row, independent in zip(actual['rows'], actual['independent_checks']):
        assert row['correct_before'] + row['wrong_before'] == row['total'] == 100
        assert row['accepted'] + row['escalated'] == 100
        assert row['assumed_sensitivity'] == row['assumed_specificity'] == .8
        assert row['missing_verdict'] == row['unknown_correctness'] == 0
        assert row['accepted_precision'] == pytest.approx(independent['independent_precision'])
        assert row['accepted_error_rate'] == pytest.approx(independent['independent_accepted_risk'])
        assert row['wrong_return_rate'] == pytest.approx(independent['independent_wrong_return'])
    rows = actual['rows']
    assert [r['wrong_prevalence'] for r in rows] == [0, .2, .5, .8, 1]
    assert rows[0]['observed_specificity'] is None
    assert rows[-1]['sensitivity'] is None
    assert [r['accepted_precision'] for r in rows] == pytest.approx([1, 16 / 17, .8, .5, 0])
    assert actual['missing_verdict'] == [dict(verdict=v, count=n, denominator=20)
                                       for v, n in [('yes', 10), ('no', 9), ('unparseable', 1)]]
    assert 'known binary' in actual['missing_status']
    for nb in (saved, executed):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)


def test_tables_and_axes_without_network(monkeypatch):
    import matplotlib
    matplotlib.use('Agg')

    def denied(*a, **kw):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    ns = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    assert ns['report'] == ns['report_before']
    assert len(ns['denominators']) == 7
    assert len(ns['counts']) == 5
    assert len(ns['rates']) == 5
    for ax in ns['axes']:
        assert ax.get_ylim()[0] == 0
        assert 'Incorrect-solution prevalence' in ax.get_xlabel()
        assert '[fraction, 0–1]' in ax.get_ylabel()
        assert ax.get_legend() is not None
    ns['plt'].close('all')
