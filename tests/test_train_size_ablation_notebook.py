"""AP099: real helper captures, offline execution, and persisted notebook evidence."""
import builtins
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import pandas as pd
import pytest

from examples.train_size_manifest_offline import run_example, build_fixture, content_hash

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/56_train_size_ablation_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    ns = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap099')}
    real_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in {'torch', 'transformers', 'sentence_transformers', 'requests', 'httpx'}:
            raise AssertionError(f'Heavy backend/API forbidden: {name}')
        return real_import(name, *args, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden')

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded_import)
        for target, attr in [(socket.socket, 'connect'), (socket.socket, 'connect_ex'),
                             (socket, 'create_connection'), (socket, 'getaddrinfo')]:
            patch.setattr(target, attr, denied)
        for cell in notebook.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), ns)
    return ns


def test_delegates_to_ap050_without_sampler_or_evaluator():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(c.source for c in nb.cells if c.cell_type == 'code')
    assert 'import run_example, build_fixture, content_hash, SEED, FRACTIONS' in code
    assert code.count('run_example(') == 1
    for forbidden in ['.fit(', 'run_train_size_ablation(', '.sample(', 'read_csv(', 'read_parquet(']:
        assert forbidden not in code
    text = '\n'.join(c.source for c in nb.cells)
    for term in ['RecordingRouter', 'pending', 'not_reviewed', 'không phải learning curve', 'held-out']:
        assert term in text


def test_counts_membership_hashes_and_disjoint(executed):
    ns = executed
    expected = run_example()
    assert ns['report'] == expected
    assert ns['counts'].fraction.tolist() == [.1, .25, .5, 1.]
    assert ns['counts'].n_train_groups.tolist() == [2, 5, 10, 20]
    assert ns['counts'].n_train_rows.tolist() == [m['n_train_rows'] for m in expected['manifests']]
    assert ns['membership'].review_status.eq('not_reviewed').all()
    train, evaluation = build_fixture()
    assert ns['metadata']['fixture_sha256'] == content_hash(expected['fixture'])
    for m, check in zip(expected['manifests'], ns['checks'], strict=True):
        selected = train.loc[train.id.isin(m['ids'])]
        assert set(selected.id).isdisjoint(evaluation.id)
        assert set(selected.group_id).isdisjoint(evaluation.group_id)
        assert ns['text_keys'](selected).isdisjoint(ns['text_keys'](evaluation))
        assert content_hash(selected.to_dict('records')) == m['fit_input_sha256']
        assert check['fit_hash_matches'] and check['nested']
        assert check['id_overlap'] == check['group_overlap'] == check['question_overlap'] == 0


def test_artifacts_and_plot_axes(executed):
    ns = executed
    root = ns['ARTIFACT_ROOT']
    assert json.loads((root / 'observed.json').read_text()) == ns['observed']
    pd.testing.assert_frame_equal(pd.read_csv(root / 'counts.csv'), ns['counts'])
    pd.testing.assert_frame_equal(pd.read_csv(root / 'fit_membership.csv'), ns['membership'])
    assert (root / 'train_size.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
    manifest = json.loads((root / 'artifact_manifest.json').read_text())
    assert len(manifest) == 5
    for name, digest in manifest.items():
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
    for ax, unit in zip(ns['axes'], ['rows', 'groups']):
        assert ax.get_ylim()[0] == 0
        assert unit in ax.get_ylabel() and '%' in ax.get_xlabel()
        assert ax.get_legend() is not None


def test_saved_run_all_outputs_match_helper():
    nb = nbformat.read(NOTEBOOK, as_version=4)
    cells = [c for c in nb.cells if c.cell_type == 'code']
    assert all(c.execution_count is not None for c in cells)
    assert [c.execution_count for c in cells] == list(range(1, len(cells) + 1))
    outputs = [o for c in cells for o in c.outputs]
    assert not any(o.output_type == 'error' for o in outputs)
    evidence = [o.data['application/json'] for o in outputs if 'application/json' in o.get('data', {})]
    assert len(evidence) == 1
    expected = run_example()
    assert evidence[0]['manifests'] == expected['manifests']
    assert evidence[0]['metadata']['seed'] == 42
    for key in ['fixture_sha256', 'train_input_sha256', 'evaluation_input_sha256']:
        assert evidence[0]['metadata'][key] == expected[key]
    assert evidence[0]['metadata']['heldout_auc_apgr'] == 'pending'
    assert sum('image/png' in o.get('data', {}) for o in outputs) == 1
    html = '\n'.join(o.get('data', {}).get('text/markdown', '') for o in outputs)
    for manifest in expected['manifests']:
        for member in manifest['members']:
            assert member['id'] in html and member['group_id'] in html
