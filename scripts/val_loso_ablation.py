"""AP9407: compare fixed BGE-M3 heads on assigned cascade validation IDs only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from . import cascade_val_panel as panel, train_cv_loso as cv
else:
    import cascade_val_panel as panel
    import train_cv_loso as cv


OUTPUT = cv.ROOT / 'data/processed/audits/2026-12-26/val-loso'
ARTIFACT = cv.ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP9407'
TRAIN_SHA = 'e3b249c4cc21dd79d59dafe810023c903a04995276967b01d83dfcc4e5281515'
MANIFEST_SHA = 'd71ac50186146e753c291c930359954a373dca3d0f9fa93db25cb27f5ffaa1ab'
KEYS = ['id', 'group_id', 'source']


def load_inputs():
    val, excluded = panel.load_cascade_val_panel()
    manifest = cv.EMBEDDINGS / 'emb_manifest.json'
    ids_file = cv.EMBEDDINGS / 'emb_bge-m3_ids.json'
    matrix = cv.EMBEDDINGS / 'emb_bge-m3.npy'
    paths = [cv.LABELS, manifest, ids_file, matrix, panel.DATASET, panel.PLAN, panel.EXPORT,
             Path(__file__).resolve(), Path(cv.__file__), Path(panel.__file__)]
    hashes = {p: cv.sha256(p) for p in paths}
    if hashes[cv.LABELS] != TRAIN_SHA or hashes[manifest] != MANIFEST_SHA:
        raise ValueError('Diagnostic training labels or BGE manifest changed')
    assets = json.loads(manifest.read_text())['artifacts']
    for path in (ids_file, matrix):
        if hashes[path] != assets[path.name]['sha256']:
            raise ValueError('Embedding matrix/ID mapping hash mismatch')
    train = pd.DataFrame(map(json.loads, cv.LABELS.read_text().splitlines()))
    # The diagnostic labels omit split. Establish it by matching the pinned registry,
    # not by assuming every label in the file belongs to train.
    registry = pd.DataFrame(row for row in map(json.loads, panel.DATASET.read_text().splitlines())
                            if row['split'] == 'train')
    keys = KEYS + ['question']
    train = train.merge(registry[keys + ['split']], on=keys, how='left', validate='one_to_one')
    if not train.split.eq('train').all():
        raise ValueError('Training ID/source/group/question mismatch with train registry')
    ids = json.loads(ids_file.read_text())
    embeddings = np.load(matrix, mmap_mode='r', allow_pickle=False)
    return (train, val, excluded, registry, ids, embeddings,
            {str(p.relative_to(cv.ROOT)): digest for p, digest in hashes.items()})


def membership(frame):
    """Order-independent SHA-256 of sorted [id,group_id,source] tuples."""
    rows = sorted(frame[KEYS].itertuples(index=False, name=None))
    raw = json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode()
    result = dict(rows=len(frame), groups=frame.group_id.nunique(),
                  members_sha256=hashlib.sha256(raw).hexdigest())
    if 'correct_local' in frame:
        positive = int(frame.correct_local.sum())
        result.update(positive=positive, negative=len(frame) - positive)
    return result


def folds(train, val, excluded, registry):
    """Preflight every split and purge even groups with unlabeled held-source rows."""
    all_val = pd.concat([val, excluded], ignore_index=True)
    if not train.split.eq('train').all() or not all_val.split.eq('val').all():
        raise ValueError('Expected only train and val splits')
    if not val.status.eq('assigned').all() or not excluded.status.isin(['unknown_review', 'incomplete']).all():
        raise ValueError('Invalid assigned/excluded partition')
    if all_val.id.duplicated().any() or set(registry.id) & set(all_val.id):
        raise ValueError('Train/validation ID overlap or duplicate validation ID')
    if set(registry.group_id) & set(all_val.group_id):
        raise ValueError('Train/validation group overlap')
    if not set(map(tuple, train[KEYS].values)) <= set(map(tuple, registry[KEYS].values)):
        raise ValueError('Training ID/source/group mismatch')
    sources = set(cv.SOURCES)
    if set(train.source) != sources or set(val.source) != sources or not set(excluded.source) <= sources:
        raise ValueError('Expected four sources for both train and assigned val')
    result = {}
    for name in cv.SOURCES:
        held_groups = registry.loc[registry.source == name, 'group_id']
        other = train.source != name
        purge = other & train.group_id.isin(held_groups)
        fit = np.flatnonzero(other & ~purge)
        if set(train.iloc[fit].source) != sources - {name}:
            raise ValueError('LOSO must retain exactly the three other sources')
        result[name] = (fit, np.flatnonzero(val.source == name), train.loc[purge])
    return result


def metric(y, groups, scores, repeats, *, other=None, reason=None):
    if len(np.unique(y)) != 2:
        reason = 'single_class_validation'
    if reason:
        return dict(value=None, ci95=None, reason=reason, valid_bootstraps=0, requested_bootstraps=0)
    value = cv.auc(y, scores)
    if other is not None:
        value -= cv.auc(y, other)
    ci = cv.interval(y, scores, groups, other=other, repeats=repeats)
    return dict(value=value, reason=None if ci['ci95'] else 'no_two_class_resamples', **ci)


def evaluate(train, val, excluded, registry, ids, embeddings, hashes, repeats=1000):
    if repeats < 1:
        raise ValueError('Expected positive bootstrap count')
    splits = folds(train, val, excluded, registry)
    # Only select vectors for the diagnostic train and assigned val IDs.
    labeled = pd.concat([train, val], ignore_index=True)[KEYS + ['correct_local']]
    frame, x = cv.align_inputs(labeled, ids, embeddings)
    y = frame.correct_local.to_numpy(dtype=int)
    full = np.arange(len(train))
    validation = np.arange(len(train), len(frame))
    control = cv.fit_predict(x, y, full, validation) if len(np.unique(y[full])) == 2 else None
    results, predictions = [], []
    for name, (fit, idx, purged) in splits.items():
        target = validation[idx]
        cohort = val.iloc[idx]
        groups = cohort.group_id.to_numpy()
        truth = y[target]
        baseline = control[idx] if control is not None else None
        loso = cv.fit_predict(x, y, fit, target) if len(np.unique(y[fit])) == 2 else None
        full_error = 'single_class_full_train' if baseline is None else None
        loso_error = 'single_class_loso_train' if loso is None else None
        results.append(dict(
            source=name, train_source=membership(train[train.source == name]),
            loso_train=membership(train.iloc[fit]), purged=membership(purged),
            val=membership(cohort), excluded=membership(excluded.loc[excluded.source == name, KEYS]),
            full_auc=metric(truth, groups, baseline, repeats, reason=full_error),
            loso_auc=metric(truth, groups, loso, repeats, reason=loso_error),
            delta_loso_minus_full=metric(truth, groups, loso, repeats, other=baseline,
                                         reason=full_error or loso_error)))
        for i, row in enumerate(cohort[KEYS].to_dict('records')):
            predictions.append(dict(**row, correct_local=bool(truth[i]),
                                    p_full=None if baseline is None else float(baseline[i]),
                                    p_loso=None if loso is None else float(loso[i])))
    return dict(task='AP9407', target='correct_local', seed=cv.SEED, input_sha256=hashes,
                head='BGE-M3; fit-only StandardScaler + LogisticRegression(C=1, liblinear, max_iter=2000)',
                bootstrap='95% percentile, paired validation groups within source, fixed scores, skip one-class draws',
                membership_hash='SHA256 of sorted [id,group_id,source] rows, compact JSON UTF-8',
                train_registry=membership(registry[KEYS]), full_train=membership(train),
                train_val_group_disjoint=True, assigned_val=membership(val), excluded=membership(excluded[KEYS]),
                excluded_status=excluded.status.value_counts().to_dict(), sources=results), predictions


def report(summary):
    def show(metric):
        if metric['value'] is None:
            return 'null: ' + metric['reason']
        ci = metric['ci95']
        bounds = f'[{ci[0]:.4f}, {ci[1]:.4f}]' if ci else metric['reason']
        return f"{metric['value']:.4f} {bounds}"

    lines = [
        '# AP9407 — AUC dự đoán Local đúng trên val theo nguồn', '',
        f"Đối chứng fit một lần trên toàn bộ {summary['full_train']['rows']} nhãn train diagnostic "
        f"(registry có {summary['train_registry']['rows']} dòng train). LOSO bỏ nguồn và cả nhóm liên nguồn "
        'của nguồn đó trước fit. Train và val không chung nhóm. Không đánh giá split test.', '',
        f"{summary['assigned_val']['rows']} ID assigned; loại {summary['excluded']['rows']} "
        f"({summary['excluded_status']}). Cùng BGE-M3, scaler chỉ fit trên tập huấn luyện tương ứng, "
        f"logistic C=1, seed {summary['seed']}. +/− là số đúng/sai của Local.", '',
        '| Nguồn | Val dòng/nhóm | +/− | Loại | Train LOSO | Purge | AUC toàn train | AUC LOSO | Δ LOSO − toàn train |',
        '|---|---:|---:|---:|---:|---:|---:|---:|---:|',
    ]
    for row in summary['sources']:
        v = row['val']
        lines.append(f"| {row['source']} | {v['rows']}/{v['groups']} | {v['positive']}/{v['negative']} | "
                     f"{row['excluded']['rows']} | {row['loso_train']['rows']} | {row['purged']['rows']} | "
                     f"{show(row['full_auc'])} | {show(row['loso_auc'])} | {show(row['delta_loso_minus_full'])} |")
    lines.extend(['', 'CI 95% percentile: 1.000 lần lấy mẫu nhóm val có hoàn lại theo từng nguồn, dùng cùng '
                  'nhóm cho hai điểm số, bỏ lượt chỉ một lớp. Không fit lại; CI không phản ánh biến thiên train. '
                  'Δ còn chịu ảnh hưởng của giảm cỡ train; không suy rộng cho ID bị loại hay toàn bộ nguồn.', '',
                  'Tái lập: `.venv/bin/python scripts/val_loso_ablation.py`. Bản kê SHA-256 đầu vào, thành viên, '
                  'số lượt hợp lệ và điểm ghép cặp: `data/processed/audits/2026-12-26/val-loso/`.', ''])
    return '\n'.join(lines)


def main():
    summary, predictions = evaluate(*load_inputs())
    OUTPUT.mkdir(parents=True, exist_ok=True)
    ARTIFACT.mkdir(parents=True, exist_ok=True)
    scores = OUTPUT / 'paired_val.jsonl'
    scores.write_text(''.join(json.dumps(row, allow_nan=False) + '\n' for row in predictions), encoding='utf-8')
    summary['paired_val_sha256'] = cv.sha256(scores)
    (OUTPUT / 'summary.json').write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    (ARTIFACT / 'report.md').write_text(report(summary), encoding='utf-8')


if __name__ == '__main__':
    main()
