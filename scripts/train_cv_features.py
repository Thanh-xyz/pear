"""Offline TRAIN-CV diagnostic, never a validation/test performance estimate."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
from scipy.stats import t
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.features import FEATURE_COLUMNS, extract_question_features

LABELS = ROOT / 'data/processed/audits/2026-12-23/kaggle-bundle-v2/train_labels_diagnostic.jsonl'
EMBEDDINGS = ROOT / 'data/processed/kaggle-outputs/2026-12-21/bge-m3'
OUTPUT = ROOT / 'data/processed/autopilot/20261222-sol2/artifacts/AP8008'
SEED = 42


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def load_inputs():
    """Fixed read allowlist: no dataset fallback or label discovery."""
    frame = pd.read_json(LABELS, lines=True, dtype={'id': str, 'group_id': str})
    required = ['id', 'group_id', 'source', 'question', 'correct_local']
    if len(frame) != 724 or frame[required].isna().any().any() or frame.id.duplicated().any():
        raise ValueError('Expected 724 complete, uniquely identified train rows')
    for col in ['id', 'group_id', 'source', 'question']:
        if not frame[col].map(lambda x: isinstance(x, str) and bool(x.strip())).all():
            raise ValueError('Invalid text field: ' + col)
    if not frame.correct_local.map(lambda x: isinstance(x, (bool, np.bool_))).all():
        raise ValueError('correct_local must be boolean, not missing/error labels')
    if 'split' in frame and not frame['split'].eq('train').all():
        raise ValueError('Non-train row')
    manifest_path = EMBEDDINGS / 'emb_manifest.json'
    manifest = json.loads(manifest_path.read_text())
    if manifest['model_name'] != 'BAAI/bge-m3':
        raise ValueError('Wrong embedding model')
    paths = [LABELS, manifest_path, ROOT / 'src/features.py', Path(__file__).resolve()]
    for name in ['emb_bge-m3.npy', 'emb_bge-m3_ids.json']:
        path = EMBEDDINGS / name
        if digest(path) != manifest['artifacts'][name]['sha256']:
            raise ValueError('Embedding artifact hash mismatch: ' + name)
        paths.append(path)
    ids = json.loads((EMBEDDINGS / 'emb_bge-m3_ids.json').read_text())
    if not isinstance(ids, list) or any(not isinstance(x, str) for x in ids) or len(set(ids)) != len(ids):
        raise ValueError('Embedding IDs must be a unique string list')
    matrix = np.load(EMBEDDINGS / 'emb_bge-m3.npy', mmap_mode='r', allow_pickle=False)
    if matrix.shape != (len(ids), 1024):
        raise ValueError('Unexpected embedding shape')
    positions = {key: i for i, key in enumerate(ids)}
    if set(frame.id) - positions.keys():
        raise ValueError('Missing train embeddings')
    # Only select train rows; no embedding from another split enters fitting.
    selected = np.array(matrix[[positions[key] for key in frame.id]], copy=True)
    if not np.isfinite(selected).all():
        raise ValueError('Nonfinite train embeddings')
    return frame, selected, [{'path': str(p.relative_to(ROOT)), 'sha256': digest(p)} for p in paths]


def summarize(scores):
    valid = np.array([s for s in scores if s is not None], dtype=float)
    mean = float(valid.mean()) if len(valid) else None
    sd = float(valid.std(ddof=1)) if len(valid) > 1 else None
    half = float(t.ppf(.975, len(valid) - 1) * sd / np.sqrt(len(valid))) if sd is not None else None
    return dict(mean_auc=mean, sd_auc=sd, valid_folds=len(valid),
                ci95_unclipped=[mean - half, mean + half] if half is not None else None,
                ci_method='Descriptive Student-t interval across dependent fold AUCs; not a formal generalization CI')


def evaluate(frame, embeddings, n_splits=5):
    if frame.group_id.nunique() < n_splits:
        raise ValueError('Not enough groups')
    manual = extract_question_features(frame.question).astype(float)
    emb_cols = [f'emb_{i}' for i in range(embeddings.shape[1])]
    x = pd.concat([pd.DataFrame(embeddings, columns=emb_cols), manual.reset_index(drop=True)], axis=1)
    x['source'] = frame.source.to_numpy()
    y = frame.correct_local.to_numpy(dtype=int)
    groups = frame.group_id.to_numpy()
    splits = list(GroupKFold(n_splits=n_splits).split(x, y, groups))
    results = {}
    for name, cols, source in [('embedding', emb_cols, False),
                               ('embedding_manual22', emb_cols + list(FEATURE_COLUMNS), False),
                               ('embedding_manual22_source', emb_cols + list(FEATURE_COLUMNS), True)]:
        folds = []
        for fold, (train, holdout) in enumerate(splits, 1):
            assert not set(groups[train]) & set(groups[holdout])
            transforms = [('numeric', StandardScaler(), cols)]
            if source:
                transforms.append(('source', OneHotEncoder(handle_unknown='ignore', sparse_output=False), ['source']))
            model = Pipeline([('features', ColumnTransformer(transforms)),
                              ('classifier', LogisticRegression(C=1., solver='lbfgs', max_iter=3000, random_state=SEED))])
            auc, reason = None, None
            if len(np.unique(y[train])) < 2 or len(np.unique(y[holdout])) < 2:
                reason = 'single_class_train_or_holdout'
            else:
                model.fit(x.iloc[train], y[train])
                if int(model['classifier'].n_iter_.max()) >= 3000:
                    raise RuntimeError('Logistic regression did not converge')
                auc = float(roc_auc_score(y[holdout], model.predict_proba(x.iloc[holdout])[:, 1]))
            folds.append(dict(fold=fold, auc=auc, unavailable_reason=reason,
                n_train=len(train), n_holdout=len(holdout),
                groups_train=len(set(groups[train])), groups_holdout=len(set(groups[holdout])),
                positives_holdout=int(y[holdout].sum()),
                holdout_ids=frame.iloc[holdout].id.tolist()))
        results[name] = dict(folds=folds, **summarize([f['auc'] for f in folds]))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=OUTPUT)
    args = parser.parse_args()
    frame, embeddings, pins = load_inputs()
    results = evaluate(frame, embeddings)
    report = dict(title='TRAIN-CV DIAGNOSTIC ONLY — feature ablation', target='correct_local',
        n=len(frame), n_groups=int(frame.group_id.nunique()), seed=SEED,
        splitter='GroupKFold(5), deterministic unshuffled; seed used by classifier',
        input_pins=pins, manual_features=list(FEATURE_COLUMNS), results=results,
        class_counts={col: frame[col].value_counts().to_dict() for col in
                      ['correct_local', 'correct_flash', 'correct_pro']},
        source_counts=frame.source.value_counts().to_dict(),
        model='LogisticRegression(C=1, lbfgs); fold-local StandardScaler and OneHotEncoder',
        limitations=[
            'TRAIN-CV only: no validation/test labels, answers or metrics were read.',
            'Shared precomputed BGE-M3 array is memory-mapped; only train IDs are selected.',
            'Source one-hot risks memorizing source difficulty; GroupKFold is not leave-one-source-out.',
            'Flash/Pro are nearly all correct, so they offer insufficient minority signal; target is correct_local.',
            'Fold training sets overlap: t interval is descriptive, not a formal generalization CI.',
            'No hyperparameter search; ablation selection on these same folds may be optimistic.',
            'Does not evaluate calibration; AUC measures ranking only.',
        ])
    out = args.output_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / 'features.json').write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(10, 5), layout='constrained')
    for i, (name, result) in enumerate(results.items()):
        ax.scatter([i] * 5, [f['auc'] if f['auc'] is not None else np.nan for f in result['folds']], alpha=.65)
        if result['mean_auc'] is not None:
            ax.plot(i, result['mean_auc'], marker='_', markersize=24, color='black')
    ax.set(xticks=range(3), xticklabels=['BGE-M3', '+ 22 manual', '+ source one-hot'],
           ylabel='Holdout fold ROC AUC', ylim=(0, 1),
           title=f'TRAIN-CV diagnostic ONLY (n={len(frame)}, groups={frame.group_id.nunique()})\nDots: folds; black: mean; not val/test')
    fig.savefig(out / 'features_train_cv.png', dpi=160)
    plt.close(fig)
    lines = ['# TRAIN-CV DIAGNOSTIC ONLY — AP8008', '',
             f'n={len(frame)}; groups={frame.group_id.nunique()}; seed={SEED}; 5 GroupKFold folds.',
             '', '| Features | Fold AUCs | Mean | SD | Descriptive 95% CI (unclipped) |',
             '|---|---|---|---|---|']
    for name, result in results.items():
        lines.append(f"| {name} | {[f['auc'] for f in result['folds']]} | {result['mean_auc']} | {result['sd_auc']} | {result['ci95_unclipped']} |")
    lines += ['', '## Limits', *['- ' + s for s in report['limitations']], '',
              '## Class counts', json.dumps(report['class_counts'], indent=2), '',
              '## Provenance', 'Full input SHA-256 pins and fold holdout IDs: `features.json`.',
              'Requested audit destination is outside writer allowlist; artifacts remain here for coordinator publication.',
              'No API/network call. Source feature gains must not be interpreted as causal or cross-source generalization.']
    (out / 'report_train_cv.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'n': len(frame), 'groups': report['n_groups'],
                      'mean_auc': {k: v['mean_auc'] for k, v in results.items()}}))


if __name__ == '__main__':
    main()
