"""AP416: clean offline execution, saved output parity and AP183 controls."""
import hashlib
import json
from pathlib import Path
import socket

import nbformat
from nbclient import NotebookClient
import numpy as np
import pytest

from examples.calibration_fit_isolation_offline import ATOL, run_notebook_control

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/calibration_fit_isolation_offline.ipynb'


def payload(nb):
    return next(o['data']['application/json'] for c in nb.cells
                for o in c.get('outputs', [])
                if 'application/json' in o.get('data', {}))


@pytest.fixture(scope='module')
def executed():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nb.cells.insert(0, nbformat.v4.new_code_cell(
        "import socket\n"
        "def denied(*a, **kw):\n    raise AssertionError('network forbidden')\n"
        "socket.socket.connect = denied\nsocket.socket.connect_ex = denied\n"
        "socket.create_connection = denied\nsocket.getaddrinfo = denied\n"))
    return NotebookClient(nb, timeout=120, kernel_name='python3',
                          resources={'metadata': {'path': str(ROOT)}}).execute()


def test_saved_clean_kernel_and_harness_parity(executed):
    saved = nbformat.read(NOTEBOOK, as_version=4)
    report = payload(executed)
    assert report == payload(saved)
    assert report['provenance']['seed'] == 183
    assert report['provenance']['review_status'] == 'not_reviewed'
    assert report['provenance']['synthetic'] is True
    for path, expected in report['provenance']['source_sha256'].items():
        assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected
    from examples.calibration_fit_isolation_offline import make_fixture
    assert hashlib.sha256(json.dumps(make_fixture(), sort_keys=True).encode()).hexdigest() == report['provenance']['fixture_sha256']
    for method, result in report['controls'].items():
        assert result == run_notebook_control(method)
    for nb in (saved, executed):
        cells = [c for c in nb.cells if c.cell_type == 'code']
        assert all(c.execution_count is not None for c in cells)
        outputs = [o for c in cells for o in c.outputs]
        assert not any(o.output_type == 'error' for o in outputs)
        assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
        assert any('text/html' in o.get('data', {}) for o in outputs)


@pytest.mark.parametrize('method', ['platt', 'isotonic'])
def test_state_probability_invariance_and_nonvacuous_control(method):
    result = run_notebook_control(method)
    for mode in ('invert', 'permute', 'drop'):
        assert result['variant_states'][mode] == result['state_before'] == result['state_after']
        np.testing.assert_allclose(result['variants'][mode], result['predictions'], rtol=0, atol=ATOL)
    assert result['negative_state']['learned'] != result['state_before']['learned']
    assert result['negative_max_delta'] > .05
    metrics = {(r['scenario'], r['tier']): r for r in result['metrics']}
    for tier in ('local', 'flash', 'pro'):
        assert metrics['drop', tier]['brier'] is None
        assert metrics['drop', tier]['n_known'] == 0
        assert metrics['drop', tier]['n_missing'] == 19
        assert metrics['baseline', tier]['n_known'] == 19
        assert metrics['invert', tier]['brier'] != metrics['baseline', tier]['brier']


def test_figure_semantics_and_no_presentation_mutation(monkeypatch):
    import matplotlib
    matplotlib.use('Agg')
    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)
    namespace = {}
    for cell in nbformat.read(NOTEBOOK, as_version=4).cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), namespace)
    assert namespace['report'] == namespace['report_before']
    assert len(namespace['invariance']) == 8
    assert len(namespace['metrics']) == 24
    for ax in namespace['axes']:
        assert ax.get_ylim() == (0, 1)
        assert ax.get_xlabel() == 'Evaluation-label intervention'
        assert 'Brier score' in ax.get_ylabel()
        assert ax.get_legend() is not None
    namespace['plt'].close('all')
