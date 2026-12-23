"""AP409: execute thin view offline; fixture oracle and independent fit/plot checks."""
import ast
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

from examples import feature_embedding_coordinates_offline as harness
from src.features import extract_question_features

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/feature_embedding_coordinates_offline.ipynb'
FIXTURE_SHA256 = '6bf613b928ebfdadd890e3c2c01ee212f37f3412aff26054042fab3f22da0e70'


def test_notebook_offline_oracle_membership_fit_and_plot(tmp_path, monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('AP409 cannot use network/encoder/API')

    monkeypatch.chdir(tmp_path)
    for name in ('connect', 'connect_ex'):
        monkeypatch.setattr(socket.socket, name, denied)
    for name in ('create_connection', 'getaddrinfo'):
        monkeypatch.setattr(socket, name, denied)
    calls, fits = [], []
    original_run = harness.run_example
    original_fit = harness.StandardScaler.fit

    def fit_spy(self, X, *args, **kwargs):
        fits.append(np.array(X, copy=True))
        return original_fit(self, X, *args, **kwargs)

    def run_spy():
        result = original_run()
        # Scramble paired records independently of fixture / matrix order.
        result['paired'] = pd.DataFrame(result['paired']).sample(frac=1, random_state=409).to_dict('records')
        calls.append(result)
        return result

    monkeypatch.setattr(harness.StandardScaler, 'fit', fit_spy)
    monkeypatch.setattr(harness, 'run_example', run_spy)
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    allowed_imports = {'pathlib', 'sys', 'json', 'hashlib', 'numpy', 'pandas',
                       'matplotlib.pyplot', 'IPython.display', 'src.features',
                       'examples.feature_embedding_coordinates_offline'}
    for cell in nb.cells:
        if cell.cell_type != 'code':
            continue
        for node in ast.walk(ast.parse(cell.source)):
            if isinstance(node, ast.Import):
                assert all(alias.name in allowed_imports for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                assert node.module in allowed_imports
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {'eval', 'exec', '__import__', 'open'}
    ns = {'AP409_REPO_ROOT': ROOT}
    try:
        for cell in nb.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
        assert len(calls) == 1
        run = calls[0]
        assert run['report']['fixture_sha256'] == FIXTURE_SHA256
        assert run['report']['seed'] == 324
        assert run['report']['permutation'] == [1, 0, 2]
        assert run['report']['n_fits'] == 18
        assert len(run['paired']) == 216
        assert ns['provenance']['review_status'] == 'not_reviewed'
        assert ns['paired_by_id'].shape[0] == 36
        for (variant, identity), row in ns['paired_by_id'].iterrows():
            # Independent oracle: parity defines class; one-sided swap flips it.
            positive = int(identity.rsplit('-', 1)[1]) % 2 == 1
            target = 'toy-positive' if positive else 'toy-negative'
            opposite = 'toy-negative' if positive else 'toy-positive'
            assert row[('prediction', 'original')] == target
            assert row[('prediction', 'synchronized')] == target
            assert row[('prediction', 'eval_only')] == opposite
            assert row[('probability_delta', 'synchronized')] <= 1e-7
            assert row[('probability_delta', 'eval_only')] > 0.9
        expected_train = {f'train-{i:02}' for i in range(24)}
        expected_eval = {f'eval-{i:02}' for i in range(12)}
        train = pd.DataFrame(run['fixture']['train']).set_index('id')
        # Harness fits scaler twice per condition: actual API + independent reference.
        assert len(fits) == 12
        for i, (condition, matrices) in enumerate(run['matrices'].items()):
            for matrix in matrices.values():
                assert set(matrix['train_ids']) == expected_train
                assert set(matrix['eval_ids']) == expected_eval
            ids = matrices['embedding_only']['train_ids']
            expected = extract_question_features(train.loc[ids].question).to_numpy()
            for actual in fits[2*i:2*i+2]:
                np.testing.assert_array_equal(actual, expected)
            assert run['results'][condition].source_vocabulary == ('source-0', 'source-1')
        assert ns['fit_isolation'].scaler_fit_rows.eq(24).all()
        assert ns['fit_isolation'].scaler_mean_train_only.all()
        assert ns['fit_isolation'].scaler_variance_train_only.all()
        assert ns['fit_isolation'].vocabulary_train_only.all()
        assert ns['fit_isolation'].eval_ids_in_train.eq(0).all()
        checks = ns['row_invariance']
        assert len(checks) == 9 and checks.n_eval_pairs.eq(12).all()
        assert checks.changed_predictions.eq(0).all() and checks.within_atol.all()
        for ax in ns['axes']:
            assert ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
            assert len(ax.lines) == 3
        for line in ns['axes'][0].lines:
            np.testing.assert_array_equal(line.get_ydata(), [0, 0, -100])
        for i, variant in enumerate(ns['variants']):
            rows = ns['coordinate_metrics'].query('variant == @variant').set_index('condition').loc[ns['conditions']]
            np.testing.assert_array_equal(ns['axes'][1].lines[i].get_ydata(), rows.max_probability_delta)
        assert not list(tmp_path.iterdir())
    finally:
        plt.close('all')


def test_saved_run_outputs_and_identity():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    assert not any(o.output_type == 'error' for c in cells for o in c.outputs)
    assert sum('image/png' in o.get('data', {}) for c in cells for o in c.outputs) == 1
    text = ''.join(o.get('text', '') for c in cells for o in c.outputs if o.output_type == 'stream')
    provenance = json.loads(text)
    assert provenance['fixture_sha256'] == FIXTURE_SHA256
    assert provenance['harness_sha256'] == hashlib.sha256((ROOT / 'examples/feature_embedding_coordinates_offline.py').read_bytes()).hexdigest()
    assert provenance['n_train'] == 24 and provenance['n_eval'] == 12
    assert provenance['usage'] is None and provenance['cost_usd'] is None
    markdown = '\n'.join(c.source for c in nb.cells if c.cell_type == 'markdown')
    assert 'AUC/APGR' in markdown and 'not_reviewed' in markdown
    assert 'not every encoder' in markdown.lower()
