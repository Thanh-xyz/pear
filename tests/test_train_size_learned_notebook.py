"""AP151: learned notebook parity, real fitting and saved clean-kernel evidence."""
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression

from examples import train_size_learned_offline as helper

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/68_train_size_learned_offline.ipynb'


def execute_notebook(directory, monkeypatch):
    fits = []
    original = LogisticRegression.fit

    def fit(self, x, y, *args, **kwargs):
        fits.append((self, len(x), np.unique(y).tolist()))
        return original(self, x, y, *args, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('network forbidden')

    monkeypatch.setattr(LogisticRegression, 'fit', fit)
    for target, name in [(socket, 'create_connection'), (socket, 'getaddrinfo'),
                         (socket.socket, 'connect'), (socket.socket, 'connect_ex')]:
        monkeypatch.setattr(target, name, denied)
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': directory}
    nb = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(nb)
    for cell in nb.cells:
        if cell.cell_type == 'code':
            exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns, fits


def test_helper_delegation_only():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    assert 'from examples.train_size_learned_offline import run_example' in code
    assert code.count('run_example(') == 1
    for forbidden in ['.fit(', 'LogisticRegression(', 'run_train_size_ablation(',
                      'roc_auc_score(', '.sample(', 'read_csv(', 'read_parquet(']:
        assert forbidden not in code
    assert 'not_reviewed' in code


def test_actual_fit_tables_probabilities_and_isolation(tmp_path, monkeypatch):
    expected = helper.run_example()
    ns, fits = execute_notebook(tmp_path, monkeypatch)
    assert ns['report'] == expected
    assert len(fits) == 12 and len({id(f[0]) for f in fits}) == 12
    assert [f[1] for f in fits] == [n for n in [16, 40, 80, 160] for _ in range(3)]
    assert all(f[2] == [0, 1] for f in fits)
    assert ns['counts'].n_train_groups.tolist() == [2, 5, 10, 20]
    assert ns['counts'].train_percent.tolist() == [10, 25, 50, 100]
    assert ns['membership'].review_status.eq('not_reviewed').all()
    pd.testing.assert_frame_equal(ns['metrics'], pd.DataFrame(expected['results']))
    train, evaluation = helper.build_fixture()
    for manifest, (_, row) in zip(expected['manifests'], ns['counts'].iterrows(), strict=True):
        selected = train.loc[train.id.isin(manifest['ids'])]
        assert helper.content_hash(selected.to_dict('records')) == row.fit_input_sha256
        assert row.evaluation_input_sha256 == expected['evaluation_input_sha256']
        assert set(selected.id).isdisjoint(evaluation.id)
        assert set(selected.group_id).isdisjoint(evaluation.group_id)
        assert set(selected.question.map(helper.normalized_question)).isdisjoint(
            evaluation.question.map(helper.normalized_question))
        for tier in helper.TIERS:
            for label in ('0', '1'):
                assert row[f'{tier}_class_{label}'] == manifest['class_counts'][tier][label]
        subset = ns['probabilities'].loc[ns['probabilities'].fraction.eq(manifest['fraction'])]
        assert subset.evaluation_id.tolist() == evaluation.id.tolist()
        np.testing.assert_array_equal(subset[[f'p_{t}' for t in helper.TIERS]], manifest['heldout_probabilities'])
    directory = ns['RUN_DIR']
    hashes = json.loads((directory / 'artifact_manifest.json').read_text())
    assert {'report.md', 'learning_curve.png', 'heldout_probabilities.csv', 'learned_ablation.json'} <= hashes.keys()
    for name, digest in hashes.items():
        assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == digest
    assert (directory / 'learning_curve.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    for ax in ns['axes']:
        assert '%' in ax.get_xlabel() and ax.get_ylabel() and ax.get_legend()
        assert ax.get_ylim()[0] == 0 and 'Synthetic' in ax.get_title()


def test_undefined_metrics_preserve_null(tmp_path, monkeypatch):
    train, evaluation = helper.build_fixture()
    evaluation['correct_pro'] = True
    evaluation['cost_pro'] = None
    monkeypatch.setattr(helper, 'build_fixture', lambda seed: (train, evaluation))
    ns, _ = execute_notebook(tmp_path, monkeypatch)
    assert ns['metrics'][['pro_auc', 'apgr']].isna().all().all()
    saved = json.loads((ns['RUN_DIR'] / 'observed.json').read_text())
    assert all(r['pro_auc'] is None and r['apgr'] is None for r in saved['results'])


def test_saved_clean_run_outputs():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    observed = [o.data['application/json'] for o in outputs
                if 'application/json' in o.get('data', {})][-1]
    expected = helper.run_example()
    assert observed['results'] == expected['results']
    assert observed['metadata']['evaluation_input_sha256'] == expected['evaluation_input_sha256']
    assert len(observed['probabilities']) == 192
    assert [r['n_train_rows'] for r in observed['counts']] == [16, 40, 80, 160]
