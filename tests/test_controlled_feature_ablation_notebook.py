"""AP035 notebook interface: synthetic only, network/heavy backends forbidden."""
import builtins
import hashlib
import json
from pathlib import Path
import socket

import nbformat
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / 'notebooks/52_controlled_feature_ablation_offline.ipynb'


@pytest.fixture(scope='module')
def executed(tmp_path_factory):
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    nbformat.validate(notebook)
    namespace = {'__name__': '__main__', 'ARTIFACT_ROOT': tmp_path_factory.mktemp('ap095-ablation')}
    real_import = builtins.__import__

    def guarded_import(name, *args, **kwargs):
        if name.split('.')[0] in {'torch', 'transformers', 'sentence_transformers', 'requests', 'httpx'}:
            raise AssertionError(f'Backend/API forbidden: {name}')
        return real_import(name, *args, **kwargs)

    def denied(*args, **kwargs):
        raise AssertionError('Network forbidden in AP035')

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(builtins, '__import__', guarded_import)
        patch.setattr(socket.socket, 'connect', denied)
        patch.setattr(socket.socket, 'connect_ex', denied)
        patch.setattr(socket, 'create_connection', denied)
        patch.setattr(socket, 'getaddrinfo', denied)
        for cell in notebook.cells:
            if cell.cell_type == 'code':
                exec(compile(cell.source, str(NOTEBOOK), 'exec'), namespace)
    return namespace


def test_shared_head_embedding_split_and_seed(executed):
    ns = executed
    result = ns['result']
    assert list(result.variants) == ['embedding_only', 'embedding_manual', 'embedding_manual_source']
    base, manual, source = result.variants.values()
    assert set(ns['train'].group_id).isdisjoint(ns['evaluation'].group_id)
    assert ns['split_summary'].n_rows.tolist() == [12, 6]
    assert ns['split_summary'].n_groups.tolist() == [6, 3]
    for variant in result.variants.values():
        assert variant.head.get_params() == base.head.get_params()
        assert variant.head.random_state == ns['SEED'] == 35
        np.testing.assert_array_equal(variant.train_features[:, :4], base.train_features)
        np.testing.assert_array_equal(variant.eval_features[:, :4], base.eval_features)
    np.testing.assert_array_equal(source.train_features[:, :manual.train_features.shape[1]], manual.train_features)
    assert result.metrics.diagnostic_only.tolist() == [False, False, True]
    assert result.metrics.n_features.tolist() == [4, 4 + ns['m'], 6 + ns['m']]


def test_train_only_preprocessing_and_unknown_metrics(executed):
    ns = executed
    result = ns['result']
    assert result.source_vocabulary == ('toy_a', 'toy_b')
    assert ns['unseen'].sum() == 2
    np.testing.assert_array_equal(result.variants['embedding_manual_source'].eval_features[ns['unseen'], -2:], np.zeros((2, 2)))
    assert int(result.manual_scaler.n_samples_seen_) == 12
    np.testing.assert_allclose(result.manual_scaler.mean_, ns['extract_question_features'](ns['train'].question).mean())
    metrics = ns['metrics']
    assert metrics.n_known.tolist() == [5] * 3
    assert metrics.n_unknown.tolist() == [1] * 3
    np.testing.assert_allclose(metrics.accuracy_known, metrics.n_correct / 5)
    np.testing.assert_allclose(metrics.known_coverage, [5 / 6] * 3)
    assert ns['metadata']['production_threshold'] is None
    assert ns['metadata']['real_feature_ablation'] == 'pending'
    assert ns['metadata']['review_status'] == 'not_reviewed'


def test_artifacts_fixture_hash_and_fixed_embeddings(executed):
    ns = executed
    root = ns['ARTIFACT_ROOT']
    assert root != ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP035'
    fixture = json.loads((root / 'fixture.json').read_text())
    canonical = json.dumps(fixture, sort_keys=True, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    assert hashlib.sha256(canonical.encode()).hexdigest() == ns['fixture_sha256']
    for key, vector in fixture['embeddings'].items():
        seed = int.from_bytes(hashlib.sha256(f"35:{key}".encode()).digest()[:8], 'big')
        np.testing.assert_array_equal(vector, np.random.default_rng(seed).normal(size=4))
    manifest = json.loads((root / 'manifest.json').read_text())
    assert len(manifest) == 6
    for name, digest in manifest.items():
        assert (root / name).resolve().is_relative_to(root.resolve())
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
    pd.testing.assert_frame_equal(pd.read_csv(root / 'metrics.csv'), ns['metrics'], check_dtype=False)


def test_notebook_delegates_feature_fit_to_ap030():
    notebook = nbformat.read(NOTEBOOK, as_version=4)
    code = '\n'.join(cell.source for cell in notebook.cells if cell.cell_type == 'code')
    assert 'from eval.feature_ablation import run_embedding_feature_ablation' in code
    assert code.count('run_embedding_feature_ablation(') == 1
    for forbidden in ['.fit(', '.fit_transform(', 'StandardScaler(', 'OneHotEncoder(', 'read_csv(', 'np.load(']:
        assert forbidden not in code
    text = '\n'.join(cell.source for cell in notebook.cells)
    assert '04_ablation.ipynb' in text
    assert 'diagnostic_only' in text and 'pending' in text and 'SYNTHETIC' in text


def test_normalized_content_disjoint_and_canonical_groups(executed):
    ns = executed
    combined = pd.concat([ns['train'], ns['evaluation']], ignore_index=True)
    combined['content_key'] = combined.question.map(ns['normalize_fixture_question'])
    assert combined.groupby('content_key').group_id.nunique().eq(1).all()
    assert combined.groupby('content_key').split.nunique().eq(1).all()
    assert combined.content_key.nunique() == 9
    assert ns['content_overlap'] == set()
    assert ns['metadata']['normalized_content_overlap'] == 0
    assert combined.review_status.eq('not_reviewed').all()


@pytest.mark.parametrize('duplicate', [' tính   1+1? ', 'TÍNH 1+1?', 'Ti\u0301nh 1+1?', 'Tính １＋１?'])
def test_content_guard_rejects_normalized_duplicates_across_distinct_groups(executed, duplicate):
    train = pd.DataFrame({'question': ['Tính 1+1?'], 'group_id': ['train_group']})
    evaluation = pd.DataFrame({'question': [duplicate], 'group_id': ['eval_group']})
    assert set(train.group_id).isdisjoint(evaluation.group_id)
    with pytest.raises(AssertionError, match='Normalized synthetic question overlap'):
        executed['assert_fixture_content_disjoint'](train, evaluation)
