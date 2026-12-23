"""AP364: execute the thin notebook offline and inspect numeric/plot wiring."""
import hashlib
import json
from pathlib import Path
import socket

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import nbformat
import numpy as np
import pandas as pd
import pytest

from examples import feature_regularization_control_offline as harness

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/feature_regularization_control_offline.ipynb'


def test_notebook_offline_execution_and_control_wiring(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('AP364 must remain offline')

    monkeypatch.chdir(tmp_path)
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo'):
        monkeypatch.setattr(socket, name, denied)
    reference = harness.run_experiment()
    original = harness.run_experiment
    calls = []

    def spy(*args, **kwargs):
        actual = original(*args, **kwargs)
        calls.append(actual)
        return actual

    monkeypatch.setattr(harness, 'run_experiment', spy)
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    ns = {'AP364_REPO_ROOT': ROOT}
    try:
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert len(calls) == 4
        assert all(result == reference for result in calls)
        assert ns['result'] == reference
        summary = ns['summary']
        pd.testing.assert_frame_equal(summary[list(reference['metrics'][0])],
                                      pd.DataFrame(reference['metrics']))
        assert summary.C.tolist() == [harness.BASE_C, harness.BASE_C,
                                      harness.BASE_C / harness.COPIES]
        assert summary.n_features.tolist() == [3, 12, 12]
        assert summary.converged.all()
        assert (summary.n_iter < harness.MAX_ITER).all()
        fixed, adjusted = summary.iloc[1], summary.iloc[2]
        assert fixed.max_probability_delta > harness.MIN_FIXED_PROB_CHANGE
        assert fixed.effective_norm_delta > harness.COEF_ATOL
        assert adjusted.max_probability_delta <= harness.PROB_ATOL
        assert adjusted.effective_coef_max_delta <= harness.COEF_ATOL
        assert adjusted.effective_norm_delta <= harness.COEF_ATOL
        assert ns['probabilities'].index.tolist() == [
            row['id'] for row in reference['fixture']['evaluation']]
        assert len(ns['probabilities']) == 80
        for i, (variant, fit) in enumerate(reference['fits'].items()):
            assert summary.iloc[i].fit_sha256 == harness.digest(fit['fit_inputs'])
            raw = np.array(fit['coef'])
            effective = raw.reshape(1, fit['copies'], 3).sum(axis=1)
            np.testing.assert_allclose(ns['effective_coefficients'][variant],
                                       effective[0], rtol=0, atol=0)
            assert summary.iloc[i].raw_coef_norm == pytest.approx(np.linalg.norm(raw))
            assert summary.iloc[i].effective_coef_norm == pytest.approx(np.linalg.norm(effective))
            np.testing.assert_array_equal(ns['axes'][0].lines[i].get_ydata(), effective[0])
            np.testing.assert_array_equal(ns['axes'][1].lines[i].get_ydata(), fit['probabilities'])
            np.testing.assert_array_equal(ns['axes'][1].lines[i].get_xdata(), np.arange(80))
        isolation = ns['isolation']
        assert len(isolation) == 9
        assert set(isolation.intervention) == {'inverted', 'arbitrary', 'dropped'}
        assert isolation.filter(like='_unchanged').to_numpy().all()
        for ax in ns['axes']:
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
        assert ns['axes'][1].get_ylim() == (0, 1)
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_clean_run_outputs_and_provenance():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [cell for cell in nb.cells if cell.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    text = ''.join(o.get('text', '') for c in cells for o in c.outputs
                   if o.output_type == 'stream')
    provenance = json.loads(text)
    reference = harness.run_experiment()
    assert provenance['fixture_sha256'] == reference['fixture_sha256']
    assert provenance['criteria'] == reference['criteria']
    assert provenance['versions'] == reference['versions']
    assert provenance['seed'] == harness.SEED
    assert provenance['review_status'] == 'not_reviewed'
    assert provenance['evaluation_labels_used'] is False
    assert provenance['harness_sha256'] == hashlib.sha256(
        (ROOT / 'examples/feature_regularization_control_offline.py').read_bytes()).hexdigest()
