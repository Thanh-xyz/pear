"""AP9406: paired, fixed-head validation diagnostic; no CV or threshold selection."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import rankdata
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from eval.feature_ablation import run_embedding_feature_ablation
from scripts import cascade_val_panel as panel
from scripts.train_cv_features import EMBEDDINGS, FEATURE_COLUMNS, LABELS, SEED, digest, load_inputs

OUTPUT = ROOT / 'data/processed/audits/2026-12-26/val-feature-ablation'
ARTIFACT = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP9406'
TRAIN_SHA = 'e3b249c4cc21dd79d59dafe810023c903a04995276967b01d83dfcc4e5281515'
MANIFEST_SHA = 'd71ac50186146e753c291c930359954a373dca3d0f9fa93db25cb27f5ffaa1ab'
VAL_IDS_SHA = 'b59923f80b5744fe39c174b6d8e4000053d3e44ca1d760ccdb5d4c164d59031e'
FIELDS = ['id', 'group_id', 'question', 'source']
HEAD = dict(C=1.0, solver='lbfgs', max_iter=3000, random_state=SEED)
REPLICATES = 5000


def ids_hash(frame):
    return sha256(json.dumps(frame.id.tolist(), ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def load_panel():
    # The pinned manifest binds both the ordered ID file and the matrix. The CV
    # loader verifies both hashes, model, dimensions, IDs and train selection.
    if digest(LABELS) != TRAIN_SHA or digest(EMBEDDINGS / 'emb_manifest.json') != MANIFEST_SHA:
        raise ValueError('Train or BGE manifest SHA-256 mismatch')
    train, train_matrix, pins = load_inputs()
    val, excluded = panel.load_cascade_val_panel()
    if ids_hash(val) != VAL_IDS_SHA or len(FEATURE_COLUMNS) != 22:
        raise ValueError('Unexpected validation order or manual feature contract')
    ids = json.loads((EMBEDDINGS / 'emb_bge-m3_ids.json').read_text())
    matrix = np.load(EMBEDDINGS / 'emb_bge-m3.npy', mmap_mode='r', allow_pickle=False)
    positions = {key: i for i, key in enumerate(ids)}
    if set(val.id) - positions.keys():
        raise ValueError('Missing validation embeddings')
    val_matrix = matrix[[positions[key] for key in val.id]]
    vectors = dict(zip(train.id, train_matrix, strict=True))
    vectors.update(zip(val.id, val_matrix, strict=True))
    for path in (panel.DATASET, panel.PLAN, panel.EXPORT, Path(panel.__file__),
                 ROOT / 'eval/feature_ablation.py', Path(__file__).resolve()):
        pins.append(dict(path=str(path.relative_to(ROOT)), sha256=digest(path)))
    return train, val, excluded, vectors, pins


def target(frame, split):
    if frame.columns.has_duplicates or ('split' in frame and not frame['split'].eq(split).all()):
        raise ValueError('Duplicate columns or wrong split')
    if 'status' in frame and not frame.status.eq('assigned').all():
        raise ValueError('Only assigned outcomes allowed')
    if not frame.correct_local.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError('Expected boolean correct_local')
    if frame.correct_local.nunique() != 2:
        raise ValueError('ROC AUC needs two classes')
    return frame.correct_local.to_numpy(dtype=int)


def fit_variants(train, val, vectors):
    y = target(train, 'train')
    target(val, 'val')
    # Strict projection: no outcome columns in the eval frame or feature blocks.
    x = train[FIELDS].assign(target=y.astype(str))
    z = val[FIELDS]
    if train.id.duplicated().any() or val.id.duplicated().any() or set(train.id) & set(val.id):
        raise ValueError('Duplicate ID')
    if set(train.group_id) & set(val.group_id):
        raise ValueError('Train/val group overlap')
    keys = train.id.tolist() + val.id.tolist()
    if set(keys) != set(vectors):
        raise ValueError('Embedding ID mismatch')
    matrix = np.stack([vectors[key] for key in keys])
    if matrix.ndim != 2 or matrix.dtype.kind not in 'iuf' or not np.isfinite(matrix).all():
        raise ValueError('Invalid embedding matrix')
    # Match the train-CV numeric scaling policy. The shared helper separately
    # standardizes the 22 manual columns and learns the train-only vocabulary.
    scaler = StandardScaler().fit(matrix[:len(train)])
    scaled = dict(zip(keys, scaler.transform(matrix), strict=True))
    with threadpool_limits(limits=1):
        fit = run_embedding_feature_ablation(
            x, z, scaled, target_col='target', evaluator=lambda *_: {},
            head=LogisticRegression(**HEAD), seed=SEED)
        scores = {}
        for name, variant in fit.variants.items():
            if variant.head.n_iter_.max() >= HEAD['max_iter']:
                raise RuntimeError('Logistic regression did not converge')
            positive = variant.head.classes_.tolist().index('1')
            scores[name] = variant.head.predict_proba(variant.eval_features)[:, positive]
    return fit, pd.DataFrame(scores, index=val.id)


def paired_bootstrap(y, scores, groups, repeats=REPLICATES, seed=SEED):
    """Sample entire groups with replacement, sharing each draw across heads."""
    y = np.asarray(y, dtype=bool)
    scores = np.asarray(scores, dtype=float)
    _, inverse = np.unique(groups, return_inverse=True)
    blocks = [np.flatnonzero(inverse == i) for i in range(inverse.max() + 1)]
    if len(blocks) < 2 or len(y) != len(groups) or scores.shape[0] != len(y):
        raise ValueError('Need aligned rows and at least two groups')
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(repeats):
        indices = np.concatenate([blocks[i] for i in rng.integers(len(blocks), size=len(blocks))])
        positive = y[indices]
        n = int(positive.sum())
        if not 0 < n < len(indices):
            continue
        # Mann-Whitney ROC AUC with average ranks for ties, all models at once.
        ranks = rankdata(scores[indices], axis=0, method='average')
        auc = (ranks[positive].sum(axis=0) - n * (n + 1) / 2) / (n * (len(indices) - n))
        draws.append(auc - auc[0])
    if not draws:
        raise ValueError('No valid bootstrap replicates')
    return np.quantile(draws, [.025, .975], axis=0), len(draws)


def evaluate(train, val, excluded, vectors, pins, repeats=REPLICATES):
    fit, scores = fit_variants(train, val, vectors)
    y = target(val, 'val')
    auc = np.array([roc_auc_score(y, scores[name]) for name in scores])
    ci, valid = paired_bootstrap(y, scores, val.group_id, repeats)
    results = fit.metrics.set_index('variant').loc[scores.columns].rename_axis('variant').reset_index()
    results['auc_local'] = auc
    results['delta_vs_embedding'] = auc - auc[0]
    results['delta_ci95_low'], results['delta_ci95_high'] = ci
    return dict(target='correct_local=True', seed=SEED, head='LogisticRegression', params=HEAD,
                sklearn=sklearn.__version__, input_pins=pins,
                preprocessing='StandardScaler on train embedding and manual blocks; train one-hot, unknown=all zero',
                manual_features=list(FEATURE_COLUMNS), source_vocabulary=list(fit.source_vocabulary),
                unseen_val_sources=int((~val.source.isin(fit.source_vocabulary)).sum()),
                train_groups=train.group_id.nunique(), val_groups=val.group_id.nunique(),
                train_positive=int(train.correct_local.sum()), val_positive=int(y.sum()),
                excluded=len(excluded), excluded_status=excluded.status.value_counts().to_dict(),
                ordered_ids_sha256={k: ids_hash(f) for k, f in
                                    [('train', train), ('val', val), ('excluded', excluded)]},
                bootstrap=dict(method='paired val group percentile 95%, fixed fits; skip single-class draws',
                               requested=repeats, valid=valid, seed=SEED),
                results=results.to_dict('records'), limitations=[
                    'Source is diagnostic only: may memorize dataset difficulty and fail under source shift.',
                    'Assigned validation only; exclusions may bias AUC. No threshold tuning or test evaluation.',
                    'Intervals condition on fitted heads, not training uncertainty or multiple comparisons.'])


def save(report, output):
    from matplotlib.figure import Figure

    output.mkdir(parents=True, exist_ok=True)
    table = pd.DataFrame(report['results'])
    table.to_csv(output / 'metrics.csv', index=False)
    (output / 'metrics.json').write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    fig = Figure(figsize=(9, 3.5), layout='constrained')
    ax, delta = fig.subplots(1, 2, sharey=True)
    rows = [2, 1, 0]
    ax.scatter(table.auc_local, rows)
    ax.set(yticks=rows, yticklabels=['BGE-M3', '+ manual 22', '+ manual 22 + source*'],
           xlabel='Local ROC AUC', ylim=(-.5, 2.5))
    for i, a in zip(rows, table.auc_local):
        ax.annotate(f'{a:.4f}', (a, i), xytext=(0, 8), textcoords='offset points', ha='center')
    ax.margins(x=.25)
    delta.axvline(0, linestyle=':', color='gray')
    delta.hlines(rows, table.delta_ci95_low, table.delta_ci95_high)
    delta.scatter(table.delta_vs_embedding, rows)
    delta.set_xlabel('Δ vs BGE-M3 (paired group 95% CI)')
    fig.suptitle(f"Assigned validation (n={table.n_eval.iloc[0]}) · *diagnostic only")
    fig.savefig(output / 'ablation.png', dpi=160)


def main():
    report = evaluate(*load_panel())
    save(report, OUTPUT)
    ARTIFACT.mkdir(parents=True, exist_ok=True)
    rows = pd.DataFrame(report['results'])
    text = f"""# AP9406 — AUC local trên validation, không chạy CV

Tái lập: `.venv/bin/python scripts/val_feature_ablation.py`. Kết quả: `{OUTPUT.relative_to(ROOT)}`.
724 train ({report['train_groups']} nhóm), 475 val assigned ({report['val_groups']} nhóm),
loại riêng {report['excluded_status']}; không quy missing thành sai. Helper panel chỉ dùng phần test
trong kiểm định danh/phủ của file chung, không lấy vào fit hay tính điểm. BGE-M3 có trên đĩa;
manifest và cặp ID/matrix được kiểm SHA-256. ID theo thứ tự, pin đầu vào và tham số ở metrics.json.

Ba head logistic giống nhau (C=1, lbfgs, tối đa 3000 vòng, seed {SEED}); scaler embedding và
22 cột thủ công, từ điển nguồn đều học từ train. Nguồn lạ thành vector 0; số dòng val lạ:
{report['unseen_val_sources']}. Chỉ dùng question và tùy cấu hình thêm source, không tối ưu threshold.

```
{rows.to_string(index=False)}
```

CI percentile của chênh lệch AUC trên cùng lượt lấy lại nhóm val có hoàn lại,
{report['bootstrap']['valid']}/{REPLICATES} lượt hợp lệ; nhóm ở đây đều đơn mẫu.
CI chứa 0 không chứng minh cải thiện hay tương đương. CI cố định train/head, chưa hiệu chỉnh
đa so sánh; loại 18 dòng có thể gây thiên lệch. Nguồn chỉ để chẩn đoán: có thể ghi nhớ độ khó
của bộ dữ liệu; không suy rộng sang nguồn mới hay dùng làm tiêu chí thay đổi routing.
"""
    (ARTIFACT / 'report.md').write_text(text, encoding='utf-8')
    print(rows.to_string(index=False))


if __name__ == '__main__':
    main()
