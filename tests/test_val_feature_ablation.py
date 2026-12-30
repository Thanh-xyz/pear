import json

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler

from scripts import val_feature_ablation as ab


@pytest.fixture
def inputs():
    train = pd.DataFrame(dict(id=list('abcd'), group_id=list('1123'), source=list('xxyy'),
                              question=['Tính 1', 'Tính 2', 'Tính 3', 'Tính 4'],
                              split='train', correct_local=[True, False, True, False]))
    val = pd.DataFrame(dict(id=list('efgh'), group_id=list('4456'), source=list('zxyx'),
                            question=['Tính 5000', 'Tính 6', '7+8?', 'Tính 8'], split='val',
                            status='assigned', correct_local=[False, True, True, False]))
    vectors = {k: np.array([i, i ** 2]) for i, k in reversed(list(enumerate('abcdefgh')))}
    return train, val, vectors


@pytest.mark.parametrize('field,value,match', [
    ('id', 'b', 'Duplicate ID'), ('group_id', '2', 'group overlap'),
    ('question', '  Ti\u0301nh   1 ', 'content overlap'), ('split', 'test', 'split'),
    ('status', 'unknown_review', 'assigned'), ('correct_local', None, 'boolean')])
def test_reject_overlap_and_bad_labels(inputs, field, value, match):
    train, val, vectors = inputs
    val[field] = val[field].astype(object)
    val.loc[0, field] = value
    with pytest.raises(ValueError, match=match):
        ab.fit_variants(train, val, vectors)


def test_id_alignment_train_scaling_unseen_source_and_head_parity(inputs):
    train, val, vectors = inputs
    fit, scores = ab.fit_variants(*inputs)
    assert scores.index.tolist() == val.id.tolist()
    base, manual, full = fit.variants.values()
    assert fit.metrics.n_features.tolist() == [2, 24, 26]
    assert fit.source_vocabulary == ('x', 'y')
    np.testing.assert_array_equal(full.eval_features[0, -2:], [0, 0])
    scaler = StandardScaler().fit([vectors[k] for k in train.id])
    for frame, attr in [(train, 'train_features'), (val, 'eval_features')]:
        expected = scaler.transform([vectors[k] for k in frame.id])
        np.testing.assert_allclose(getattr(base, attr), expected)
        np.testing.assert_array_equal(getattr(manual, attr)[:, :2], getattr(base, attr))
        np.testing.assert_array_equal(getattr(full, attr)[:, :24], getattr(manual, attr))
    for variant in fit.variants.values():
        assert variant.head.get_params() == base.head.get_params()
        assert variant.head.random_state == ab.SEED
    del vectors['e']
    with pytest.raises(ValueError, match='Embedding ID'):
        ab.fit_variants(*inputs)


def test_reject_permuted_embedding_index(tmp_path, monkeypatch):
    # A permutation is still a unique list of the right length; its hash must fail.
    import scripts.train_cv_features as cv
    manifest = cv.EMBEDDINGS / 'emb_manifest.json'
    if not manifest.exists():
        pytest.skip('Local BGE bundle absent')
    for name in ('emb_manifest.json', 'emb_bge-m3.npy'):
        (tmp_path / name).symlink_to(cv.EMBEDDINGS / name)
    name = 'emb_bge-m3_ids.json'
    ids = json.loads((cv.EMBEDDINGS / name).read_text())
    (tmp_path / name).write_text(json.dumps(ids[::-1]))
    monkeypatch.setattr(cv, 'EMBEDDINGS', tmp_path)
    monkeypatch.setattr(ab, 'EMBEDDINGS', tmp_path)
    with pytest.raises(ValueError, match='artifact hash mismatch'):
        ab.load_panel()


def test_targets_and_metadata_are_not_features(inputs):
    train, val, vectors = inputs
    original, scores = ab.fit_variants(*inputs)
    for frame in (train, val):
        for field in ['gold', 'response', 'label', 'correct_pro', 'correct_flash', 'response_sha256']:
            frame[field] = frame.correct_local.astype(int)
    val['correct_local'] = ~val.correct_local
    changed, again = ab.fit_variants(*inputs)
    pd.testing.assert_frame_equal(scores, again)
    train['correct_local'] = ~train.correct_local
    flipped, _ = ab.fit_variants(*inputs)
    for name, variant in original.variants.items():
        for other in (changed, flipped):
            for attr in ('train_features', 'eval_features'):
                np.testing.assert_array_equal(getattr(variant, attr), getattr(other.variants[name], attr))


def test_paired_bootstrap_matches_whole_group_reference_with_ties():
    y = np.array([0, 1, 1, 0])
    a = np.array([.5, .5, .1, .7])
    b = np.array([.2, .8, .9, .3])
    ci, valid = ab.paired_bootstrap(y, np.column_stack([a, b, a]), ['A', 'A', 'B', 'C'], 60)
    rng = np.random.default_rng(ab.SEED)
    ref = []
    for _ in range(60):
        ix = np.concatenate([[[0, 1], [2], [3]][i] for i in rng.integers(3, size=3)])
        if len(set(y[ix])) == 2:
            ref.append(roc_auc_score(y[ix], b[ix]) - roc_auc_score(y[ix], a[ix]))
    assert valid == len(ref) < 60
    np.testing.assert_allclose(ci[:, 1], np.quantile(ref, [.025, .975]))
    np.testing.assert_array_equal(ci[:, [0, 2]], 0)


def test_real_panel_integration(tmp_path):
    if not all(p.is_file() for p in (ab.LABELS, ab.EMBEDDINGS / 'emb_manifest.json',
                                     ab.panel.EXPORT, ab.panel.PLAN, ab.panel.DATASET)):
        pytest.skip('Local pinned data absent')
    report = ab.evaluate(*ab.load_panel(), repeats=50)
    ab.save(report, tmp_path)
    assert json.loads((tmp_path / 'metrics.json').read_text()) == report
    assert (tmp_path / 'ablation.png').read_bytes().startswith(b'\x89PNG')
    rows = pd.read_csv(tmp_path / 'metrics.csv')
    assert rows.n_features.tolist() == [1024, 1046, 1050]
    assert rows.n_train.tolist() == [724] * 3 and rows.n_eval.tolist() == [475] * 3
    assert report['excluded'] == 18 and report['val_positive'] == 219
    assert report['ordered_ids_sha256']['val'] == ab.VAL_IDS_SHA
    assert rows.auc_local.between(0, 1).all()
    np.testing.assert_allclose(rows.delta_vs_embedding, rows.auc_local - rows.auc_local.iloc[0])
