"""Offline P(correct_local): frozen train router, grouped OOF calibration on val only."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.special import expit
import sklearn
from sklearn.metrics import roc_auc_score

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import cascade_val_panel as panel
from scripts import train_cv_calibration as cv
from src.routers.threshold import fit_tier_calibrator


OUTPUT = cv.ROOT / 'data/processed/audits/2026-12-26/val-local-calibration'
REPORT = cv.ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP9404/report.md'
TRAIN_SHA = 'e3b249c4cc21dd79d59dafe810023c903a04995276967b01d83dfcc4e5281515'
MANIFEST_SHA = 'd71ac50186146e753c291c930359954a373dca3d0f9fa93db25cb27f5ffaa1ab'
SEED, FOLDS, BINS = 42, 5, 10
METHODS = ('raw', 'platt', 'isotonic')


def id_hash(ids):
    canonical = json.dumps(sorted(ids), separators=(',', ':')).encode()
    return hashlib.sha256(canonical).hexdigest()


def check_panels(train, val, excluded):
    held = pd.concat([val, excluded], ignore_index=True)
    if not held.split.eq('val').all() or not val.status.eq('assigned').all() or (
            excluded.status.eq('assigned').any()):
        raise ValueError('Expected assigned and excluded validation rows only')
    if not train.split.eq('train').all():
        raise ValueError('Non-train row in router fit')
    for frame in (train, held):
        for key in ('id', 'group_id'):
            if not all(isinstance(v, str) and v.strip() for v in frame[key]):
                raise ValueError('Missing ID/group')
    if pd.concat([train.id, held.id]).duplicated().any():
        raise ValueError('Duplicate or overlapping ID')
    if set(train.group_id) & set(held.group_id):
        raise ValueError('Train/val group overlap')
    for frame in (train, val):
        if not frame.correct_local.isin([True, False]).all():
            raise ValueError('Missing or invalid observed local target')


def align_embeddings(matrix, ids, requested):
    if (not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids)
            or matrix.ndim != 2 or matrix.shape[0] != len(ids) or len(set(ids)) != len(ids)):
        raise ValueError('Embedding ID/shape mismatch or duplicate ID')
    lookup = {key: i for i, key in enumerate(ids)}
    if not set(requested).issubset(lookup):
        raise ValueError('Missing embedding ID')
    selected = np.asarray(matrix[[lookup[i] for i in requested]], dtype=float)
    if not np.isfinite(selected).all():
        raise ValueError('Non-finite embedding')
    return selected


def load_inputs():
    # Shared loader pins the parent, plan, export and sidecar. Test IDs enter
    # its provenance checks only; neither frame contains test observations.
    val, excluded = panel.load_cascade_val_panel()
    manifest = cv.EMBEDDINGS / 'emb_manifest.json'
    ids_path = cv.EMBEDDINGS / 'emb_bge-m3_ids.json'
    features = cv.EMBEDDINGS / 'emb_bge-m3.npy'
    paths = (cv.LABELS, manifest, ids_path, features, panel.DATASET, panel.PLAN, panel.EXPORT)
    hashes = {p: cv.sha256(p) for p in paths}
    if hashes[cv.LABELS] != TRAIN_SHA or hashes[manifest] != MANIFEST_SHA:
        raise ValueError('Train labels or embedding manifest SHA-256 mismatch')
    artifacts = json.loads(manifest.read_bytes())['artifacts']
    for path in (features, ids_path):
        if hashes[path] != artifacts[path.name]['sha256']:
            raise ValueError(f'Embedding SHA-256 mismatch: {path.name}')

    train = pd.read_json(cv.LABELS, lines=True, dtype={'id': str, 'group_id': str})
    with panel.DATASET.open(encoding='utf-8') as stream:
        parent_train = {r['id']: r for r in map(json.loads, stream) if r['split'] == 'train'}
    if len(train) != 724 or train.group_id.nunique() != 699 or (len(val), len(excluded)) != (475, 18):
        raise ValueError('Unexpected pinned panel sizes')
    for row in train.itertuples():
        parent = parent_train.get(row.id)
        if not parent or any(parent[k] != getattr(row, k) for k in ('group_id', 'source', 'question')):
            raise ValueError('Train ID or metadata inconsistent with parent train split')
    train['split'] = train.id.map(lambda i: parent_train[i]['split'])
    check_panels(train, val, excluded)
    ids = json.loads(ids_path.read_bytes())
    matrix = np.load(features, mmap_mode='r', allow_pickle=False)
    x_train = align_embeddings(matrix, ids, train.id)
    x_val = align_embeddings(matrix, ids, val.id)
    return train, val, excluded, x_train, x_val, {
        str(p.relative_to(cv.ROOT)): digest for p, digest in hashes.items()}


def cross_fit(raw, y, groups, folds=FOLDS, seed=SEED):
    """Each group is held out once, with no label-based fold selection."""
    raw, y, groups = np.asarray(raw, dtype=float), np.asarray(y), np.asarray(groups)
    if raw.ndim != 1 or raw.shape != y.shape or y.shape != groups.shape:
        raise ValueError('Mismatched val arrays')
    if not np.isfinite(raw).all() or np.any((raw < 0) | (raw > 1)):
        raise ValueError('Expected finite probabilities in [0,1]')
    if not np.isin(y, [0, 1]).all() or pd.isna(groups).any():
        raise ValueError('Missing group or invalid binary target')
    output = {'raw': raw, **{m: np.full(len(y), np.nan) for m in METHODS[1:]}}
    fold_id = np.full(len(y), -1, dtype=int)
    audit = []
    for fold, (fit, score) in enumerate(cv.grouped_splits(groups, folds, seed)):
        if (set(groups[fit]) & set(groups[score]) or np.any(fold_id[score] != -1)
                or len(np.union1d(fit, score)) != len(y)):
            raise ValueError('Fold overlap or incomplete partition')
        counts = {'fold': fold}
        for side, idx in [('fit', fit), ('score', score)]:
            if len(np.unique(y[idx])) != 2:
                raise ValueError(f'Fold {fold} {side} has only one class')
            counts[side] = {'n': len(idx), 'groups': len(np.unique(groups[idx])),
                            'positives': int(y[idx].sum())}
        for method in METHODS[1:]:
            cal = fit_tier_calibrator(raw[fit], y[fit], method=method)
            if cal.fallback or cal.n_valid != len(fit):
                raise ValueError('Unexpected fallback or unobserved calibration target')
            output[method][score] = cal.predict(raw[score])
        fold_id[score] = fold
        audit.append(counts)
    if (fold_id < 0).any() or not all(np.isfinite(p).all() for p in output.values()):
        raise ValueError('Incomplete or non-finite OOF predictions')
    return output, fold_id, audit


def metrics(y, p, n_val, bins=BINS):
    if not np.isin(y, [0, 1]).all() or len(np.unique(y)) != 2 or n_val < len(y):
        raise ValueError('Need two observed classes and a valid coverage denominator')
    scores = cv.reliability(np.asarray(y, dtype=float), p, bins)
    rows = scores.pop('bins')
    scores.update(auc=float(roc_auc_score(y, p)), n=len(y), n_val=n_val,
                  coverage=len(y) / n_val, assigned_coverage=len(p) / len(y))
    return scores, rows


def evaluate():
    train, val, excluded, x_train, x_val, hashes = load_inputs()
    y = val.correct_local.to_numpy(dtype=int)
    logits = cv.router_scores(x_train, train.correct_local.to_numpy(dtype=int), x_val, SEED)
    if not np.isfinite(logits).all():
        raise ValueError('Non-finite router logits')
    predictions, fold_ids, audit = cross_fit(expit(logits), y, val.group_id)
    oof = val[['id', 'group_id', 'correct_local']].assign(fold=fold_ids, **predictions)
    panels = {name: {'n': len(f), 'groups': f.group_id.nunique(), 'sorted_ids_sha256': id_hash(f.id)}
              for name, f in [('train', train), ('assigned_val', val), ('excluded_val', excluded)]}
    summary = {
        'target': 'correct_local', 'seed': SEED, 'n_splits': FOLDS, 'folds': audit,
        'base': 'BGE-M3 + logistic C=1 fit once on train', 'sklearn': sklearn.__version__,
        'calibration': 'GroupKFold val OOF; Platt C=1 on logits; isotonic on probabilities',
        'bins': BINS, 'bin_rule': '[lower,upper), last includes 1', 'input_sha256': hashes,
        'panels': panels, 'group_overlap_train_val': 0, 'test_evaluated': False,
        'excluded_status': excluded.status.value_counts().to_dict(), 'metrics': {},
    }
    bins = []
    for method, probs in predictions.items():
        scores, rows = metrics(y, probs, len(val) + len(excluded))
        summary['metrics'][method] = scores
        bins.extend(dict(method=method, **row) for row in rows)
    return summary, pd.DataFrame(bins), oof, excluded[['id', 'group_id', 'status', 'reason']]


def plot_reliability(bins, path):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(7, 6), layout='constrained')
    ax = fig.subplots()
    ax.plot([0, 1], [0, 1], '--', color='0.4', label='Perfect calibration')
    for method, marker in zip(METHODS, ('o', 's', '^')):
        points = bins[bins.method.eq(method) & bins.n.gt(0)]
        ax.plot(points.mean_probability, points.fraction_correct, marker=marker, label=method)
    ax.set(xlim=(0, 1), ylim=(0, 1), aspect='equal', xlabel='Mean predicted P(local correct)',
           ylabel='Observed fraction local correct', title='Validation reliability · grouped OOF calibration')
    ax.grid(alpha=.2)
    ax.legend()
    fig.savefig(path, dpi=160)


def main():
    summary, bins, oof, excluded = evaluate()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    scores = pd.DataFrame.from_dict(summary['metrics'], orient='index').rename_axis('method')
    scores.to_csv(OUTPUT / 'metrics.csv')
    bins.to_csv(OUTPUT / 'bins.csv', index=False)
    oof.to_csv(OUTPUT / 'predictions.csv', index=False)
    excluded.to_csv(OUTPUT / 'excluded.csv', index=False)
    plot_reliability(bins, OUTPUT / 'reliability.png')
    result = OUTPUT / 'summary.json'
    result.write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(f'''# AP9404 — Hiệu chỉnh xác suất Local trên val

Chạy `.venv/bin/python scripts/val_local_calibration.py` từ gốc repo (offline).
Đầu ra: `{OUTPUT.relative_to(cv.ROOT)}`; SHA-256 summary.json: `{cv.sha256(result)}`.
Hash đầu vào, hash danh sách ID đã sắp xếp (JSON compact), số dòng/nhóm và lớp từng fold trong summary.json.
Manifest BGE-M3 có trên đĩa; kiểm hash manifest, ma trận và ID trước khi ghép theo ID.

Router logistic C=1 fit một lần trên 724 train có nhãn (699 nhóm), không trùng nhóm với val.
Chỉ dùng correct_local quan sát được của 475 assigned; loại 17 unknown_review và 1 incomplete.
Không suy correctness từ skipped. Test chỉ tham gia kiểm định danh trong loader chung, không fit/chấm.
GroupKFold shuffle seed 42, 5 fold; mỗi calibrator fit trên phần bù của fold ghi trong predictions.csv.
Platt và isotonic dùng fit_tier_calibrator hiện có. Raw là xác suất router chưa hiệu chỉnh.

```
{scores.to_string(float_format=lambda x: f'{x:.6f}')}
```

Brier, ECE (10 bin đều, trọng số theo số dòng) và ROC AUC tính gộp trên 475 dự báo.
Coverage tính trên toàn bộ 493 val; assigned_coverage tính trên 475 assigned.
bins.csv giữ cả bin rỗng (n=0, trung bình trống); reliability.png chỉ vẽ bin có dữ liệu.
Đây là đối chiếu trên val đã gán nhãn, không ước lượng cho phần bị loại, không chọn ngưỡng,
không thay đổi chính sách hay triển khai calibrator.
''', encoding='utf-8')
    print(scores.to_string())
    print('summary.json SHA-256:', cv.sha256(result))


if __name__ == '__main__':
    main()
