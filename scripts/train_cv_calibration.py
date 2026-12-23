"""Offline, nested grouped train-CV calibration diagnostic; never held-out evaluation.

Only the pinned train diagnostic labels and BGE-M3 artifacts are opened as data.
Outer evaluation groups are absent from BOTH router and calibrator training.
Inner GroupKFold predictions train each calibrator, not in-sample router scores.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

ROOT = Path(__file__).resolve().parents[1]
LABELS = ROOT / 'data/processed/audits/2026-12-23/kaggle-bundle-v2/train_labels_diagnostic.jsonl'
EMBEDDINGS = ROOT / 'data/processed/kaggle-outputs/2026-12-21/bge-m3'
ARTIFACT = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP8004'
REQUESTED_OUTPUT = 'data/processed/audits/2026-12-23/train-cv-ablation'


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def load_inputs():
    """No alternate label path or split option: only the approved train file."""
    paths = [LABELS, EMBEDDINGS / 'emb_manifest.json',
             EMBEDDINGS / 'emb_bge-m3_ids.json', EMBEDDINGS / 'emb_bge-m3.npy']
    hashes = {str(p.relative_to(ROOT)): sha256(p) for p in paths}
    manifest = json.loads(paths[1].read_text())
    for p in paths[2:]:
        if hashes[str(p.relative_to(ROOT))] != manifest['artifacts'][p.name]['sha256']:
            raise ValueError(f'Embedding manifest hash mismatch: {p.name}')
    frame = pd.read_json(LABELS, lines=True, dtype={'id': str, 'group_id': str})
    if len(frame) != 724:
        raise ValueError('Expected exactly 724 approved train labels')
    if frame[['id', 'group_id']].isna().any().any() or frame.id.duplicated().any():
        raise ValueError('Missing ID/group or duplicate train ID')
    for col in ['correct_local', 'correct_flash', 'correct_pro']:
        if frame[col].isna().any() or not frame[col].isin([True, False, 0, 1]).all():
            raise ValueError(f'Invalid/missing binary label: {col}')
    ids = json.loads(paths[2].read_text())
    if not isinstance(ids, list) or not all(isinstance(x, str) for x in ids):
        raise ValueError('Embedding IDs must be a string list')
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate embedding ID')
    emb = np.load(paths[3], mmap_mode='r', allow_pickle=False)
    if emb.ndim != 2 or emb.shape[0] != len(ids):
        raise ValueError('Embedding shape/ID mismatch')
    lookup = {value: i for i, value in enumerate(ids)}
    if not set(frame.id).issubset(lookup):
        raise ValueError('Train ID missing from embeddings')
    # Select only train rows before any model calculation; no held-out labels read.
    x = np.asarray(emb[[lookup[value] for value in frame.id]], dtype=np.float64)
    if not np.isfinite(x).all():
        raise ValueError('Non-finite train embedding')
    return frame, x, hashes


def grouped_splits(groups, folds, seed):
    groups = np.asarray(groups)
    if folds < 2 or len(np.unique(groups)) < folds:
        raise ValueError('Need at least folds distinct groups and folds >= 2')
    splitter = GroupKFold(n_splits=folds, shuffle=True, random_state=seed)
    return list(splitter.split(np.zeros(len(groups)), groups=groups))


def router_scores(x_train, y_train, x_eval, seed):
    if len(np.unique(y_train)) != 2:
        raise ValueError('Router fitting fold has only one class')
    # Embeddings already L2-normalized; no global preprocessing or tuning.
    model = LogisticRegression(C=1.0, solver='lbfgs', max_iter=2000,
                               tol=1e-8, random_state=seed)
    model.fit(x_train, y_train)
    return model.decision_function(x_eval)


def reliability(y, p, bins=10):
    y, p = np.asarray(y), np.asarray(p)
    if bins < 1 or y.shape != p.shape or y.ndim != 1 or not len(y):
        raise ValueError('Invalid metric shapes/bins')
    if not np.isfinite(p).all() or np.any((p < 0) | (p > 1)):
        raise ValueError('Probabilities must be finite in [0, 1]')
    bucket = np.minimum((p * bins).astype(int), bins - 1)
    rows = []
    for i in range(bins):
        mask = bucket == i
        rows.append({'lower': i / bins, 'upper': (i + 1) / bins,
                     'n': int(mask.sum()),
                     'mean_probability': float(p[mask].mean()) if mask.any() else None,
                     'fraction_correct': float(y[mask].mean()) if mask.any() else None})
    ece = sum(r['n'] / len(y) * abs(r['mean_probability'] - r['fraction_correct'])
              for r in rows if r['n'])
    return {'ece': float(ece), 'brier': float(np.mean((p - y) ** 2)), 'bins': rows}


def cross_fit(x, y, groups, folds=5, inner_folds=4, seed=42, bins=10):
    x, y, groups = np.asarray(x), np.asarray(y), np.asarray(groups)
    if x.ndim != 2 or not (len(x) == len(y) == len(groups)):
        raise ValueError('Input length/shape mismatch')
    if not np.isin(y, [0, 1]).all() or not np.isfinite(x).all():
        raise ValueError('Invalid features/target')
    predictions = {key: np.full(len(y), np.nan) for key in ['raw', 'platt', 'isotonic']}
    fold_ids = np.full(len(y), -1)
    audit = []
    fold_metrics = []
    for fold, (train, test) in enumerate(grouped_splits(groups, folds, seed)):
        inner_scores = np.full(len(train), np.nan)
        inner_audit = []
        for fit, calibrate in grouped_splits(groups[train], inner_folds, seed + fold + 1):
            inner_scores[calibrate] = router_scores(x[train[fit]], y[train[fit]],
                                                     x[train[calibrate]], seed)
            inner_audit.append({'fit_indices': train[fit].tolist(),
                                'score_indices': train[calibrate].tolist()})
        if not np.isfinite(inner_scores).all():
            raise ValueError('Incomplete inner OOF scores')
        scores = router_scores(x[train], y[train], x[test], seed)
        # Platt uses a sigmoid of an affine transform of decision scores.
        platt = LogisticRegression(C=1e6, solver='lbfgs', max_iter=2000,
                                   tol=1e-8, random_state=seed)
        platt.fit(inner_scores[:, None], y[train])
        isotonic = IsotonicRegression(out_of_bounds='clip').fit(inner_scores, y[train])
        predictions['raw'][test] = expit(scores)
        predictions['platt'][test] = platt.predict_proba(scores[:, None])[:, 1]
        predictions['isotonic'][test] = isotonic.predict(scores)
        fold_ids[test] = fold
        audit.append({'fold': fold, 'router_fit_and_calibrator_indices': train.tolist(),
                      'evaluation_indices': test.tolist(), 'inner': inner_audit})
        fold_metrics.append({'fold': fold, 'n': len(test),
                             'groups': len(np.unique(groups[test])),
                             'metrics': {k: reliability(y[test], p[test], bins)
                                         for k, p in predictions.items()}})
    if any(not np.isfinite(p).all() for p in predictions.values()):
        raise ValueError('Incomplete outer OOF coverage')
    metrics = {k: reliability(y, p, bins) for k, p in predictions.items()}
    dispersion = {}
    for method in predictions:
        dispersion[method] = {}
        for metric in ['ece', 'brier']:
            values = np.array([f['metrics'][method][metric] for f in fold_metrics])
            delta = values - np.array([f['metrics']['raw'][metric] for f in fold_metrics])
            dispersion[method][metric] = {
                'fold_mean': float(values.mean()), 'fold_sd': float(values.std(ddof=1)),
                'fold_min': float(values.min()), 'fold_max': float(values.max()),
                'paired_delta_vs_raw_mean': float(delta.mean()),
                'paired_delta_vs_raw_sd': float(delta.std(ddof=1))}
    return {'metrics': metrics, 'fold_metrics': fold_metrics,
            'fold_dispersion': dispersion, 'split_audit': audit,
            'fold_ids': fold_ids.tolist(),
            'probabilities': {k: v.tolist() for k, v in predictions.items()}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ARTIFACT,
                        help='Default is worker artifact; coordinator publishes to audit path.')
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--folds', type=int, default=5)
    parser.add_argument('--inner-folds', type=int, default=4)
    args = parser.parse_args(argv)
    frame, x, hashes = load_inputs()
    result = cross_fit(x, frame.correct_local.to_numpy(dtype=int), frame.group_id.to_numpy(),
                       folds=args.folds, inner_folds=args.inner_folds, seed=args.seed)
    result.update({'title': 'TRAIN-CV DIAGNOSTIC ONLY — nested grouped calibration',
                   'evaluation_scope': 'train_cross_validation_not_val_or_test',
                   'target': 'correct_local', 'n': len(frame),
                   'n_groups': int(frame.group_id.nunique()), 'seed': args.seed,
                   'folds': args.folds, 'inner_folds': args.inner_folds, 'ece_bins': 10,
                   'input_sha256': hashes, 'script_sha256': sha256(Path(__file__)),
                   'ids': frame.id.tolist(), 'groups': frame.group_id.tolist(),
                   'target_counts': {c: {'correct': int(frame[c].sum()),
                                         'incorrect': int((~frame[c].astype(bool)).sum())}
                                     for c in ['correct_local', 'correct_flash', 'correct_pro']},
                   'method': 'L2 normalized BGE-M3; logistic C=1; nested GroupKFold; '
                             'Platt logistic C=1e6 on inner OOF decision scores; isotonic clip',
                   'uncertainty': 'Descriptive sample SD across outer folds; NOT a confidence '
                                  'interval (training sets overlap). No hyperparameter tuning.',
                   'requested_publication_directory': REQUESTED_OUTPUT})
    import sklearn
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    result['versions'] = {'numpy': np.__version__, 'pandas': pd.__version__,
                          'sklearn': sklearn.__version__, 'matplotlib': matplotlib.__version__}
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / 'calibration.json').write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
    fig, (ax, counts) = plt.subplots(1, 2, figsize=(12, 5))
    ax.plot([0, 1], [0, 1], '--', color='gray', label='Perfect calibration')
    for method, metrics in result['metrics'].items():
        rows = [r for r in metrics['bins'] if r['n']]
        ax.plot([r['mean_probability'] for r in rows],
                [r['fraction_correct'] for r in rows], 'o-', label=method)
        counts.step([r['lower'] + .05 for r in metrics['bins']],
                    [r['n'] for r in metrics['bins']], where='mid', label=method)
    ax.set(xlim=(0, 1), ylim=(0, 1), xlabel='Mean predicted P(correct_local)',
           ylabel='Observed fraction correct', title='Nested grouped OOF reliability')
    counts.set(xlim=(0, 1), xlabel='Probability bin center', ylabel='Train rows',
               title='Bin support (10 equal-width bins)')
    ax.legend(); counts.legend()
    fig.suptitle(f'TRAIN-CV DIAGNOSTIC ONLY — n={len(frame)}, groups={result["n_groups"]}')
    fig.tight_layout()
    fig.savefig(args.output_dir / 'train_cv_reliability.png', dpi=160)
    plt.close(fig)
    lines = ['# TRAIN-CV DIAGNOSTIC ONLY — calibration (AP8004)', '',
             f'n={len(frame)}; groups={result["n_groups"]}; seed={args.seed}; '
             f'outer folds={args.folds}; inner folds={args.inner_folds}.', '',
             'Không phải kết quả val/test. Chỉ đọc nhãn train được duyệt và embedding BGE-M3; '
             'không gọi API/mạng. Outer groups không tham gia fit router, tạo inner OOF '
             'hay fit calibrator. Không dùng OOF toàn bộ rồi chia lại để calibration '
             '(cách đó có thể rò nhãn outer evaluation qua router).', '',
             '| Method | pooled ECE | pooled Brier | ECE fold SD | Brier fold SD |',
             '|---|---:|---:|---:|---:|']
    for key, values in result['metrics'].items():
        sd = result['fold_dispersion'][key]
        lines.append(f'| {key} | {values["ece"]:.6f} | {values["brier"]:.6f} | '
                     f'{sd["ece"]["fold_sd"]:.6f} | {sd["brier"]["fold_sd"]:.6f} |')
    lines += ['', 'ECE: 10 bin đều trên [0,1], trọng số theo số mẫu; p=1 thuộc bin cuối. '
              'Brier: mean((p-y)^2). Cả hai càng thấp càng tốt. Fold SD là độ lệch mô tả, '
              'không phải CI vì các tập huấn luyện chồng lấn. Fold metrics, paired delta, '
              'split indices, IDs, seed, phiên bản và SHA-256 có trong calibration.json.', '',
              '## Target và giới hạn', '']
    for key, values in result['target_counts'].items():
        lines.append(f'- {key}: {values["correct"]} đúng / {len(frame)}; '
                     f'{values["incorrect"]} sai.')
    lines += ['', 'Flash/pro gần như toàn đúng, không đủ tín hiệu ổn định cho calibration '
              'riêng; chỉ mô hình hóa correct_local. Không suy rộng sang val/test; không '
              'chọn phương pháp thắng như một kết luận tổng quát. Kích thước train nhỏ, '
              'isotonic dễ quá khớp; inner models nhỏ hơn outer models nên có score shift. '
              'Không tối ưu siêu tham số hoặc ngưỡng routing, không đổi ba tầng.', '',
              '## Provenance', '', '```json', json.dumps(hashes, indent=2), '```', '',
              '![TRAIN-CV reliability](train_cv_reliability.png)', '',
              '## Bàn giao phạm vi ghi', '',
              f'Đích đề nghị: `{REQUESTED_OUTPUT}/calibration.json` và PNG. '
              'Đích này không nằm trong Allowed write paths của brief; worker chỉ xuất '
              'vào artifact AP8004. Coordinator cần cấp quyền hoặc sao chép sau review.', '']
    (args.output_dir / 'train_cv_calibration_report.md').write_text('\n'.join(lines))
    print(json.dumps({'n': result['n'], 'groups': result['n_groups'],
                      'metrics': {k: {m: v[m] for m in ['ece', 'brier']}
                                  for k, v in result['metrics'].items()}}, indent=2))


if __name__ == '__main__':
    main()
