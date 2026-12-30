"""Post-hoc confusion and routing-error summaries for the frozen test-once run.

This is an offline analysis only: it replays the locked train-only routers and
does not select a router, threshold, or any model setting on test.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from hashlib import sha256
from pathlib import Path

import pandas as pd
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from scripts import test_router_bounds_once as once

OUTPUT = ROOT / 'data/processed/audits/2026-12-26/heldout/test-analysis'
LOCK_SHA = once.LOCK_SHA
MANIFEST = ROOT / 'data/processed/audits/2026-12-26/heldout/test-once-out/test_manifest.json'
RESULTS = ROOT / 'data/processed/audits/2026-12-26/heldout/test-once-out/test_router_bounds.csv'
LABELS = ROOT / 'data/processed/audits/2026-12-26/heldout/labels-combined.jsonl'
TIERS = once.diag.TIERS
ROUTERS = once.diag.ROUTERS


def sha(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _observed_label(row: dict) -> int | None:
    """Derive the first observed correct tier, or label 3 only if all wrong."""
    for index, tier in enumerate(TIERS):
        value = row.get(f'correct_{tier}')
        if value is None or pd.isna(value):
            return None
        if type(value) is not bool:
            raise ValueError('Invalid observed correctness')
        if value:
            return index
    return 3


def analyze(panel: pd.DataFrame, predictions: dict[str, list[int]]) -> dict[str, pd.DataFrame]:
    """Build per-router matrices, identified error bounds, and ID-only packets."""
    if panel.empty or panel.id.isna().any() or not panel.id.is_unique:
        raise ValueError('Expected nonempty unique IDs')
    if set(predictions) != set(ROUTERS):
        raise ValueError('Expected the five locked routers')
    matrices, summaries, unders, overs = [], [], [], []
    for router in ROUTERS:
        choices = predictions[router]
        if len(choices) != len(panel):
            raise ValueError('Prediction length mismatch')
        counts = {(p, label): 0 for p in range(3) for label in (*range(4), 'unknown_skipped')}
        under_n = over_n = unknown_n = 0
        for row, choice in zip(panel.to_dict('records'), choices, strict=True):
            if isinstance(choice, bool) or choice not in range(3):
                raise ValueError('Invalid predicted tier')
            label = _observed_label(row)
            counts[(choice, label if label is not None else 'unknown_skipped')] += 1
            if label is None:
                unknown_n += 1
                continue
            record = {'id': row['id'], 'source': row.get('source', 'unknown'),
                      'predicted_tier': TIERS[choice], 'observed_label_tier': label}
            if choice < label:
                # By cascade construction every cheaper tier through choice is observed wrong.
                under_n += 1
                unders.append({'router': router, **record})
            elif label < 3 and choice > label:
                # The lower tier is observed correct; higher route is over-route.
                over_n += 1
                overs.append({'router': router, **record})
        for predicted in range(3):
            matrices.append({'router': router, 'predicted_tier': TIERS[predicted],
                             **{f'label_{label}': counts[(predicted, label)] for label in range(4)},
                             'unknown_skipped': counts[(predicted, 'unknown_skipped')]})
        summaries.append({'router': router, 'assigned_n': len(panel), 'under_route_n': under_n,
                          'over_route_n': over_n, 'unknown_skipped_n': unknown_n,
                          'under_route_lower': under_n, 'under_route_upper': under_n + unknown_n,
                          'over_route_lower': over_n, 'over_route_upper': over_n + unknown_n,
                          'bound_denominator': len(panel)})
    return {'confusion_matrix.csv': pd.DataFrame(matrices),
            'route_counts_bounds.csv': pd.DataFrame(summaries),
            'under_route_ids.csv': pd.DataFrame(unders, columns=['router', 'id', 'source', 'predicted_tier', 'observed_label_tier']),
            'over_route_ids.csv': pd.DataFrame(overs, columns=['router', 'id', 'source', 'predicted_tier', 'observed_label_tier'])}


def _load_frozen():
    raw_lock = once.LOCK.read_bytes()
    if sha256(raw_lock).hexdigest() != LOCK_SHA:
        raise ValueError('Frozen lock SHA-256 mismatch')
    lock = json.loads(raw_lock)
    raw_manifest = MANIFEST.read_bytes()
    manifest = json.loads(raw_manifest)
    if (sha256(RESULTS.read_bytes()).hexdigest() != manifest['output_sha256']['test_router_bounds.csv']
            or manifest['lock_sha256'] != LOCK_SHA or manifest['selection_on_test'] is not False
            or manifest['train_only_fit'] is not True or manifest['train_assigned'] != 724
            or manifest['test_assigned'] != 465 or manifest['primary_router'] != 'R1_tree'):
        raise ValueError('Existing test-once manifest mismatch')
    inputs = once._verify(lock, LABELS)
    hashes = dict(lock['input_sha256'], test_router_bounds_script=sha(ROOT / 'scripts/test_router_bounds_once.py'))
    train, panel, excluded, _ = once._panels(lock, inputs, hashes)
    cache = once._cache(train, panel, hashes)
    if len(train) != 724 or len(panel) != 465 or len(excluded['test']) != 29:
        raise ValueError('Unexpected frozen panel sizes')
    with threadpool_limits(limits=1):
        preds = {name: once.val._route(name, train, panel[['question']], cache, 'logreg') for name in ROUTERS}
    return lock, manifest, train, panel, preds


def run(output: Path = OUTPUT) -> None:
    lock, old_manifest, train, panel, predictions = _load_frozen()
    tables = analyze(panel, predictions)
    output.mkdir(parents=True, exist_ok=False)
    for filename, table in tables.items():
        table.to_csv(output / filename, index=False, lineterminator='\n', na_rep='null')
    input_paths = [once.LOCK, MANIFEST, RESULTS, LABELS, ROOT / 'scripts/test_router_bounds_once.py',
                   ROOT / 'scripts/val_router_diagnostics.py', ROOT / 'scripts/val_router_bounds.py',
                   ROOT / 'scripts/val_router_error_profile.py']
    outputs = {name: sha(output / name) for name in tables}
    payload = {
        'mode': 'post-hoc, no selection on test', 'selection_on_test': False,
        'primary_router': lock['primary_router'], 'routers': list(ROUTERS), 'seed': 42,
        'diagnostic_threshold': 0.5, 'fit_rows': len(train), 'test_assigned': len(panel),
        'test_excluded_unknown': 29, 'r3_vectors': 'BAAI/bge-m3 cached only',
        'interpretation': 'True label is derived only from sequentially observed correctness; unknown_skipped is not imputed. Under/over counts use labels 0-2; bounds add unknown_skipped to the upper endpoint.',
        'cost_usd': None,
        'input_sha256': {str(path.relative_to(ROOT)): sha(path) for path in input_paths},
        'output_sha256': outputs,
    }
    (output / 'analysis_manifest.json').write_text(json.dumps(payload, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    run(args.output_dir)


if __name__ == '__main__':
    main()
