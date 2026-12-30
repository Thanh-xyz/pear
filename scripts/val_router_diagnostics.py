"""Fixed-point, offline diagnostics on the pinned assigned validation panel only."""

from __future__ import annotations

import argparse
import json
import sys
from hashlib import sha256
from pathlib import Path
from time import perf_counter_ns

import numpy as np
import pandas as pd
import sklearn
from sklearn.metrics import roc_auc_score
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from scripts.cascade_val_panel import (
    DATASET, EXPORT, PLAN, TIERS, _validate_val_label, load_cascade_val_panel,
)
from scripts.run_heldout_eval import (
    DEFAULT_R7_TIER_COSTS, _assert_disjoint_groups, _build_router_for_name,
)
from src.metrics import accuracy, latency_p50, latency_p95

TRAIN = ROOT / 'data/processed/audits/2026-12-23/kaggle-bundle-v2/train_labels_diagnostic.jsonl'
BGE = ROOT / 'data/processed/kaggle-outputs/2026-12-21/bge-m3'
OUTPUT = ROOT / 'data/processed/audits/2026-12-26/val-router-diagnostics'
TRAIN_SHA = 'e3b249c4cc21dd79d59dafe810023c903a04995276967b01d83dfcc4e5281515'
BGE_MANIFEST_SHA = 'd71ac50186146e753c291c930359954a373dca3d0f9fa93db25cb27f5ffaa1ab'
ROUTERS = ('R1_rule', 'R1_tree', 'R2_tfidf_binary', 'R2_tfidf_multiclass', 'R3_embed')
SEED = 42
TAU = 0.5  # Held-out default operating point; no selection, sweep, calibration or lock.


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def checked_bytes(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f'SHA-256 mismatch: {path.name}')
    return raw


def validate_train(train, parent_train, val):
    if train.id.duplicated().any() or val.id.duplicated().any() or set(train.id) & set(val.id):
        raise ValueError('Repeated or overlapping IDs')
    if not val.split.eq('val').all():
        raise ValueError('Expected val only')
    _assert_disjoint_groups(train, val)
    for row in train.to_dict('records'):
        parent = parent_train.get(row['id'])
        if (not parent or parent['split'] != 'train' or row.get('split', 'train') != 'train'
                or any(row[k] != parent[k] for k in ('group_id', 'source', 'question'))):
            raise ValueError('Train identity or split mismatch')
        flags = [row[f'correct_{t}'] for t in TIERS]
        if (not all(type(x) is bool for x in flags) or type(row['label']) is not int
                or row['label'] != (flags.index(True) if any(flags) else 3)):
            raise ValueError('Invalid train correctness or minimum label')


def load_inputs():
    assigned, excluded = load_cascade_val_panel()
    raw = checked_bytes(TRAIN, TRAIN_SHA)
    train = pd.DataFrame(json.loads(line) for line in raw.splitlines())
    if len(train) != 724:
        raise ValueError('Unexpected train count')
    parent = (json.loads(line) for line in DATASET.read_bytes().splitlines())
    parent_train = {r['id']: r for r in parent if r['split'] == 'train'}
    validate_train(train, parent_train, pd.concat([assigned, excluded]))

    meta_path = BGE / 'emb_manifest.json'
    meta = json.loads(checked_bytes(meta_path, BGE_MANIFEST_SHA))
    if meta['model_name'] != 'BAAI/bge-m3':
        raise ValueError('Wrong embedding model')
    ids_path, array_path = BGE / 'emb_bge-m3_ids.json', BGE / 'emb_bge-m3.npy'
    ids = json.loads(checked_bytes(ids_path, meta['artifacts'][ids_path.name]['sha256']))
    if (not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids)
            or len(set(ids)) != len(ids)):
        raise ValueError('Invalid embedding IDs')
    if digest(array_path) != meta['artifacts'][array_path.name]['sha256']:
        raise ValueError('Embedding SHA-256 mismatch')
    matrix = np.load(array_path, mmap_mode='r', allow_pickle=False)
    positions = {key: i for i, key in enumerate(ids)}
    selected = pd.concat([train, assigned])[['id', 'question']]
    if (matrix.shape != (len(ids), 1024) or set(selected.id) - positions.keys()
            or selected.question.duplicated().any()):
        raise ValueError('Ambiguous or missing embeddings')
    # Cache rows are not in dataset order. Never select a test or excluded vector.
    vectors = matrix[[positions[i] for i in selected.id]]
    if not np.isfinite(vectors).all():
        raise ValueError('Nonfinite embeddings')
    paths = [TRAIN, DATASET, EXPORT, PLAN, meta_path, ids_path, array_path]
    return train, assigned, excluded, dict(zip(selected.question, vectors)), paths


def summarize(panel, choices, scores=None):
    """Selected-answer correctness and minimum-tier agreement have different denominators."""
    n = len(panel)
    if 'split' not in panel or not panel['split'].isin(['val']).all():
        raise ValueError("Expected split='val' on every diagnostic panel row")
    if not n or len(choices) != n or not panel.status.eq('assigned').all():
        raise ValueError('Expected one choice per assigned row')
    observed, matches, solvable = [], 0, 0
    for row, choice in zip(panel.to_dict('records'), choices):
        _validate_val_label(row)
        if isinstance(choice, (bool, np.bool_)) or not isinstance(choice, (int, np.integer)) or choice not in range(3):
            raise ValueError('Invalid tier choice')
        tier = TIERS[choice]
        if tier not in row['skipped']:
            observed.append(row[f'correct_{tier}'])
        if row['label'] != 3:  # All wrong is not a fourth route or an alias for Pro.
            solvable += 1
            matches += int(choice == row['label'])

    auc, reason = None, 'Hard rule only; no continuous local score'
    if scores is not None:
        scores = np.asarray(scores, dtype=float)
        if scores.shape != (n,) or not np.isfinite(scores).all() or np.any((scores < 0) | (scores > 1)):
            raise ValueError('Invalid local scores')
        if panel.correct_local.nunique() == 2:
            auc, reason = float(roc_auc_score(panel.correct_local, scores)), None
        else:
            reason = 'Only one observed local class'
    skipped = n - len(observed)
    return {
        'assigned_n': n, **{f'pred_{t}': list(choices).count(i) for i, t in enumerate(TIERS)},
        'local_auc': auc, 'local_auc_n': n if auc is not None else None, 'local_auc_reason': reason,
        'local_score_levels': len(np.unique(scores)) if scores is not None else None,
        'min_tier_matches': matches, 'min_tier_n': solvable,
        'min_tier_agreement': matches / solvable if solvable else None, 'all_wrong_n': n - solvable,
        'observed_correct': sum(observed), 'observed_n': len(observed),
        'observed_accuracy': accuracy(observed), 'observed_coverage': len(observed) / n,
        'skipped_n': skipped, 'skipped_rate': skipped / n,
        'assigned_accuracy': None if skipped else accuracy(observed),
        'assigned_accuracy_reason': 'Selected tier skipped on some rows' if skipped else None,
        'accuracy': None, 'accuracy_reason': 'Full val includes excluded rows; no imputation',
        'cost_usd': None, 'cost_reason': 'No verified selected-tier costs in panel',
        'apgr': None, 'apgr_reason': 'No full curve or complete strong baseline',
        'cpt': None, 'cpt_reason': 'No cost/performance curve or complete strong baseline',
    }


def evaluate(name, train, panel, cache):
    router, unavailable, _ = _build_router_for_name(
        name, train_has_all_tier_booleans=True, seed=SEED, r3_head='logreg',
        embed_encoder=None, resolved_cache=cache if name == 'R3_embed' else None,
        r7_base_router='auto', r7_tier_costs=DEFAULT_R7_TIER_COSTS,
    )
    if router is None:
        raise ValueError(unavailable)
    if name != 'R1_rule':
        router.fit(train)
    questions = panel.question.tolist()
    choices, elapsed = [], []
    for question in questions:
        start = perf_counter_ns()
        choice, = router.route([question], TAU)
        elapsed.append((perf_counter_ns() - start) / 1e6)
        choices.append(choice)
    scores = None if name == 'R1_rule' else router.predict_proba(questions)[:, 0]
    return {
        'router': name, **summarize(panel, choices, scores),
        'score_kind': {'R1_rule': 'hard choice', 'R1_tree': 'discrete leaf probability'}.get(
            name, 'local probability'),
        'cpu_p50_ms': latency_p50(elapsed), 'cpu_p95_ms': latency_p95(elapsed),
        'latency_n': len(elapsed), 'latency_scope': 'cached vectors + head' if name == 'R3_embed'
        else 'single-question route',
    }


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + '\n', encoding='utf-8')


def run(output=OUTPUT):
    train, assigned, excluded, cache, paths = load_inputs()
    with threadpool_limits(limits=1):
        rows = [evaluate(name, train, assigned, cache) for name in ROUTERS]
    output.mkdir(parents=True, exist_ok=False)
    table, details = output / 'routers.csv', output / 'routers.json'
    pd.DataFrame(rows).to_csv(table, index=False, na_rep='null')
    write_json(details, rows)
    paths.extend([Path(__file__).resolve(), ROOT / 'scripts/cascade_val_panel.py',
                  ROOT / 'scripts/run_heldout_eval.py', ROOT / 'src/metrics.py',
                  *(ROOT / f'src/routers/{m}.py' for m in ('base', 'rule', 'tree', 'tfidf', 'embed'))])
    write_json(output / 'manifest.json', {
        'mode': 'offline_val_diagnostic_only', 'seed': SEED, 'diagnostic_threshold': TAU,
        'selection_or_lock': False, 'test_evaluated': 0, 'train_assigned': len(train),
        'train_groups': train.group_id.nunique(), 'val_assigned': len(assigned),
        'val_labels': assigned.label.value_counts().to_dict(), 'val_excluded': len(excluded),
        'excluded_status': excluded.status.value_counts().to_dict(),
        'excluded_reason': excluded.reason.value_counts().to_dict(),
        'routers': ROUTERS, 'r3_head': 'logreg', 'r3_vectors': 'BAAI/bge-m3 cached, no encoding',
        'latency': 'CPU wall ms, native threads limited to 1, one route per row, excludes fit and AUC',
        'interpretation': 'AUC target: correct_local. Agreement excludes label 3. Observed accuracy '
                          'uses a different subset per router; not comparable as full accuracy.',
        'versions': {'numpy': np.__version__, 'pandas': pd.__version__, 'sklearn': sklearn.__version__},
        'input_sha256': {str(p.relative_to(ROOT)): digest(p) for p in paths},
        'output_sha256': {p.name: digest(p) for p in (table, details)},
    })
    return rows


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(pd.DataFrame(run()).to_string(index=False))
