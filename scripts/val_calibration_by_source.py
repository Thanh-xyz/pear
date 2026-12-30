"""AP9604: source diagnostics on frozen AP9404 OOF predictions, no model fitting."""
from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import cascade_val_panel as panel
from scripts import val_local_calibration as local


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = local.OUTPUT.parent / 'val-calibration-by-source'
PINS = {
    'predictions.csv': '5a80cf32784a3dc5de7645fc422ed1f93226a4d0438281408ca4dc344a5ac529',
    'summary.json': 'b66c527cc9bb06e4cbcde279a6c6a9c32184693e394963a236b5d8462d766dde',
    'metrics.csv': '3a3ac38277d23d9dce710e196264df773c62c5b9321a1bf904e3a30cec0dbe06',
}
SEED, REPEATS, ATOL = 42, 10000, 1e-12
METHODS = ('raw', 'platt', 'isotonic')


def join_predictions(pred, assigned, folds=5, seed=42):
    """Validate the AP9404 CSV against AP9401 order and reconstructed group folds."""
    if not (assigned.split.eq('val') & assigned.status.eq('assigned')).fillna(False).all():
        raise ValueError('Expected assigned val only')
    for frame, keys in [(assigned, ['id', 'group_id', 'source']), (pred, ['id', 'group_id'])]:
        for key in keys:
            if not all(isinstance(x, str) and x.strip() for x in frame[key]):
                raise ValueError(f'Invalid {key}')
        if frame.id.duplicated().any():
            raise ValueError('Duplicate id')
    if set(pred.id) != set(assigned.id):
        raise ValueError('Prediction id mismatch')
    left = assigned[['id', 'source', 'group_id', 'correct_local']]
    right = pred[['id', 'group_id', 'correct_local', 'fold', *METHODS]]
    data = left.merge(right, on='id', validate='one_to_one', suffixes=('', '_csv'), sort=False)
    if not data.group_id.equals(data.pop('group_id_csv')):
        raise ValueError('group_id mismatch')
    observed = data.pop('correct_local_csv').map({'True': True, 'False': False})
    if not data.correct_local.isin([True, False]).all() or not observed.eq(data.correct_local).all():
        raise ValueError('correct_local mismatch')
    expected = np.full(len(data), -1, dtype=int)
    for fold, (_, score) in enumerate(local.cv.grouped_splits(data.group_id.to_numpy(), folds, seed)):
        expected[score] = fold
    if ((expected < 0).any() or not data.fold.eq(expected.astype(str)).fillna(False).all()
            or data.groupby('group_id').fold.nunique().gt(1).any()):
        raise ValueError('Invalid group fold assignment')
    for method in METHODS:
        p = data[method].astype(float)
        if not np.isfinite(p).all() or not p.between(0, 1).all():
            raise ValueError(f'Invalid probability: {method}')
        data[method] = p
    return data.sort_values('id').reset_index(drop=True)


def paired_brier(frame, seed=SEED, repeats=REPEATS):
    """Resample whole groups; keep the row-weighted estimand even for uneven sizes."""
    if repeats < 1:
        raise ValueError('Expected positive repeats')
    y = frame.correct_local.to_numpy(dtype=float)
    loss = (frame[list(METHODS)].to_numpy() - y[:, None]) ** 2
    delta = loss[:, 1:] - loss[:, :1]
    codes, groups = pd.factorize(frame.group_id, sort=True)
    n = len(groups)
    if n < 2:
        return [dict(method=m, delta_brier=float(delta[:, i].mean()) if len(frame) else None,
                     ci_low=None, ci_high=None, valid_repeats=0, reason='fewer_than_two_groups')
                for i, m in enumerate(METHODS[1:])]
    totals = np.zeros((n, delta.shape[1]))
    np.add.at(totals, codes, delta)
    sizes = np.bincount(codes)
    rng = np.random.default_rng(seed)
    samples = np.empty((repeats, delta.shape[1]))
    for start in range(0, repeats, 256):
        batch = samples[start:start + 256]
        draw = rng.integers(n, size=(len(batch), n))
        batch[:] = totals[draw].sum(axis=1) / sizes[draw].sum(axis=1)[:, None]
    if not np.isfinite(samples).all():
        raise ValueError('Non-finite bootstrap replicate')
    limits = np.percentile(samples, [2.5, 97.5], axis=0, method='linear')
    return [dict(method=m, delta_brier=float(delta[:, i].mean()), ci_low=float(limits[0, i]),
                 ci_high=float(limits[1, i]), valid_repeats=repeats, reason=None)
            for i, m in enumerate(METHODS[1:])]


def tables(data, reference, repeats=REPEATS):
    metrics, contrasts = [], []
    if 'TOTAL' in set(data.source):
        raise ValueError('Reserved source name')
    for source, frame in [*data.groupby('source', sort=True), ('TOTAL', data)]:
        y = frame.correct_local.to_numpy(dtype=float)
        base = dict(source=source, n=len(frame), groups=frame.group_id.nunique(),
                    correct_local=int(y.sum()))
        for method in METHODS:
            # Compute pooled bins directly on rows, never by averaging per-source ECE.
            scores = local.cv.reliability(y, frame[method].to_numpy(), 10)
            metrics.append(dict(**base, method=method, brier=scores['brier'], ece=scores['ece']))
        contrasts.extend(dict(**base, **row) for row in paired_brier(frame, repeats=repeats))
    scores = pd.DataFrame(metrics)
    pooled = scores[scores.source == 'TOTAL'].set_index('method')
    ref = reference.set_index('method', verify_integrity=True).loc[list(METHODS)]
    cols = ['brier', 'ece']
    if not ref.n.eq(len(data)).all() or not np.allclose(
            pooled[cols].to_numpy(), ref[cols].to_numpy(), atol=ATOL, rtol=0):
        raise ValueError('Pooled metrics differ from AP9404')
    return scores, pd.DataFrame(contrasts)


def run(output=OUTPUT, repeats=REPEATS):
    blobs, hashes = {}, {}
    for name, digest in PINS.items():
        path = local.OUTPUT / name
        blobs[name] = path.read_bytes()
        if hashlib.sha256(blobs[name]).hexdigest() != digest:
            raise ValueError(f'AP9404 digest mismatch: {name}')
        hashes[str(path.relative_to(ROOT))] = digest
    summary = json.loads(blobs['summary.json'])
    assigned, excluded = panel.load_cascade_val_panel()
    for name, frame, n in [('assigned_val', assigned, 475), ('excluded_val', excluded, 18)]:
        if len(frame) != n or summary['panels'][name]['sorted_ids_sha256'] != local.id_hash(frame.id):
            raise ValueError(f'Unexpected ID panel: {name}')
    for path in [panel.DATASET, panel.PLAN, panel.EXPORT]:
        key = str(path.relative_to(ROOT))
        hashes[key] = local.cv.sha256(path)
        if hashes[key] != summary['input_sha256'][key]:
            raise ValueError(f'AP9401 input mismatch: {key}')
    pred = pd.read_csv(io.BytesIO(blobs['predictions.csv']), dtype=str, keep_default_na=False)
    data = join_predictions(pred, assigned, summary['n_splits'], summary['seed'])
    metrics, deltas = tables(data, pd.read_csv(io.BytesIO(blobs['metrics.csv'])), repeats)
    output.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, table in [('metrics_by_source.csv', metrics), ('paired_brier.csv', deltas)]:
        table.to_csv(output / name, index=False, na_rep='null')
        files[name] = local.cv.sha256(output / name)
    manifest = {
        'task': 'AP9604', 'input_sha256': hashes, 'output_sha256': files,
        'assigned_val': summary['panels']['assigned_val'], 'excluded_val': len(excluded),
        'missing_predictions': 0, 'test_evaluated': False, 'refit': False,
        'folds': summary['n_splits'], 'fold_seed': summary['seed'],
        'bins': summary['bins'], 'bin_rule': summary['bin_rule'],
        'pooled_check': {'against': 'AP9404 metrics.csv', 'atol': ATOL, 'rtol': 0,
                         'metrics': ['brier', 'ece'], 'passed': True},
        'bootstrap': {'seed_per_scope': SEED, 'repeats': repeats, 'unit': 'group_id',
                      'interval': 'paired percentile 95%, linear', 'min_groups': 2,
                      'delta': 'row mean of method squared error minus raw squared error'},
        'limits': 'Conditional on frozen OOF predictions; no refit uncertainty. Not LOSO. '
                  'No method selection or generalization from a single source.',
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n',
                                          encoding='utf-8')
    return manifest


if __name__ == '__main__':
    print(json.dumps(run()['output_sha256']))
