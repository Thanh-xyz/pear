"""AP362 notebook parity, trace accounting, missingness and saved-output checks."""
from pathlib import Path
import json
import socket

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import pandas as pd
import pytest

from examples import chain_stopping_selection_offline as harness
from notebooks.chain_stopping_selection_view import build_view

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/chain_stopping_selection_offline.ipynb'


def test_clean_execution_parity_and_figures(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        pytest.fail('AP362 must be offline')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'getaddrinfo', denied)
    monkeypatch.setattr('src.chains.chain._default_client_factory', denied)
    original = harness.run_example
    calls = []
    def spy(*args, **kwargs):
        value = original(*args, **kwargs)
        calls.append(value)
        return value
    monkeypatch.setattr(harness, 'run_example', spy)
    ns = {'AP362_REPO_ROOT': ROOT}
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    try:
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert len(calls) == 3
        reference = original()
        assert ns['result'] == reference
        for key in ('observed', 'paired', 'histogram'):
            pd.testing.assert_frame_equal(ns['view'][key], pd.DataFrame(reference[key]))
        assert ns['accounting']['trace_calls'] == 44
        assert ns['accounting']['verify_calls'] == 16
        assert ns['reached'].n_observed.tolist() == [6, 6, 4]
        assert ns['reached'].hard.tolist() == [4, 4, 4]
        assert ns['steps'].n_calls.sum() == 44
        assert ns['steps'].cost_usd.isna().all()
        assert ns['changed']['result']['runs'] == reference['runs']
        missing = ns['missing']
        assert set(missing['paired'].id) == {c.id for c in harness.TAPE}
        assert missing['paired'].correct_delta.isna().all()
        assert missing['steps'].latency_unknown.sum() == 2
        assert missing['result']['observed'][0]['total_latency_s'] is None
        assert ns['manifest']['task_id'] == 'AP362'
        assert ns['manifest']['source_task_id'] == 'AP321'
        assert ns['manifest']['review_status'] == 'not_reviewed'
        axes = ns['axes']
        assert [p.get_height() for p in axes[0, 0].patches] == [4., 4., 7.]
        assert [list(line.get_ydata()) for line in axes[1, 0].lines] == [[2., 2.], [1., 1.]]
        for ax in axes.flat:
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
            assert ax.get_ylim()[0] == 0
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_outputs_and_hashes():
    from notebooks.chain_stopping_selection_view import provenance
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in code] == list(range(1, len(code)+1))
    assert not any(o.output_type == 'error' for c in code for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in code for o in c.outputs) == 1
    text = ''.join(o.get('text', '') for c in code for o in c.outputs if o.output_type == 'stream')
    assert json.loads(text) == provenance(build_view(), ROOT)
    html = ''.join(o.get('data', {}).get('text/html', '') for c in code for o in c.outputs)
    assert 'hard-unknown' in html and 'latency_unknown' in html
