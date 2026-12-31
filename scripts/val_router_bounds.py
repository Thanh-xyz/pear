"""Offline identification bounds for AP9408 routers on the same assigned val IDs."""

from __future__ import annotations

import argparse
import json
import sys
from io import BytesIO
from itertools import combinations
from pathlib import Path

import pandas as pd
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from scripts import val_router_diagnostics as diag

OUTPUT = diag.OUTPUT.with_name('val-router-bounds')
# AP9408 replay verified all non-latency output cells unchanged; only wall-clock
# p50/p95 vary (AP16005 report and test_val_router_latency_only_drift.py).
REFERENCE_SHA = '01a8548876a84144041176ebb17b62df778758280c95368c92b2d963136b5ecc'
# Current diagnostics source, independently pinned after the latency-only replay.
DIAGNOSTICS_SHA = 'cc528bd12a7efee2492def01e7e12d32d80eda16f27d03e1e50216f9f69a479b'
COUNTS = ['assigned_n', 'pred_local', 'pred_flash', 'pred_pro',
          'observed_correct', 'observed_n', 'skipped_n']


def _route(name, train, panel, cache, head):
    router, unavailable, _ = diag._build_router_for_name(
        name, train_has_all_tier_booleans=True, seed=diag.SEED, r3_head=head,
        embed_encoder=None, resolved_cache=cache if name == 'R3_embed' else None,
        r7_base_router='auto', r7_tier_costs=diag.DEFAULT_R7_TIER_COSTS,
    )
    if router is None:
        raise ValueError(unavailable)
    if name != 'R1_rule':
        router.fit(train)
    choices = []
    for question in panel.question:
        choice, = router.route([question], diag.TAU)
        choices.append(choice)
    return choices


def bounds(panel, predictions):
    """All choice sequences follow the same panel order; delta is A minus B."""
    n = len(panel)
    if not n or not panel.split.isin(['val']).all() or not panel.status.isin(['assigned']).all():
        raise ValueError('Expected nonempty assigned val panel')
    if panel.id.isna().any() or not panel.id.is_unique:
        raise ValueError('Missing or duplicate panel ID')

    rows, missing = {}, {}
    for name, choices in predictions.items():
        # Validates cascade slots, boolean outcomes, length and tier indices.
        stats = diag.summarize(panel, choices)
        correct = stats['observed_correct']
        rows[name] = {'router': name, **{k: stats[k] for k in COUNTS},
                      'lower_bound': correct / n, 'upper_bound': (correct + stats['skipped_n']) / n}
        missing[name] = {(identifier, choice) for identifier, skipped, choice in
                         zip(panel.id, panel.skipped, choices, strict=True)
                         if diag.TIERS[choice] in skipped}

    pairs = []
    for a, b in combinations(rows, 2):
        # Each unobserved (ID, tier) is one unknown binary outcome. Its coefficient
        # is zero if shared, +1 for A only, -1 for B only. Different tiers on the
        # same ID remain distinct even if both were skipped.
        fixed = rows[a]['observed_correct'] - rows[b]['observed_correct']
        shared = len(missing[a] & missing[b])
        lower = fixed - len(missing[b] - missing[a])
        upper = fixed + len(missing[a] - missing[b])
        pairs.append({'router_a': a, 'router_b': b, 'assigned_n': n,
                      'same_tier_n': sum(int(x == y) for x, y in
                                         zip(predictions[a], predictions[b], strict=True)),
                      'same_tier_skipped_n': shared,
                      'delta_lower_count': lower, 'delta_upper_count': upper,
                      'delta_lower_bound': lower / n, 'delta_upper_bound': upper / n})
    return pd.DataFrame(rows.values()), pd.DataFrame(pairs)


def check_counts(actual, reference):
    for table in (actual, reference):
        if table.router.duplicated().any() or set(table.router) != set(diag.ROUTERS):
            raise ValueError('Expected exactly the five AP9408 routers')
    expected = reference.set_index('router')[COUNTS].sort_index()
    if not actual.set_index('router')[COUNTS].sort_index().equals(expected):
        raise ValueError('AP9408 prediction or observation counts differ')


def run(output=OUTPUT):
    ref_manifest = diag.OUTPUT / 'manifest.json'
    ref_table = diag.OUTPUT / 'routers.csv'
    ref = json.loads(diag.checked_bytes(ref_manifest, REFERENCE_SHA))
    reference = pd.read_csv(BytesIO(diag.checked_bytes(ref_table, ref['output_sha256']['routers.csv'])))
    if (ref['seed'], ref['diagnostic_threshold'], ref['routers']) != (diag.SEED, diag.TAU, list(diag.ROUTERS)):
        raise ValueError('AP9408 configuration mismatch')
    train, assigned, excluded, cache, paths = diag.load_inputs()
    paths.extend([Path(diag.__file__).resolve(), ROOT / 'scripts/cascade_val_panel.py'])
    hashes = {str(p.relative_to(ROOT)): diag.digest(p) for p in paths}
    if hashes.get('scripts/val_router_diagnostics.py') != DIAGNOSTICS_SHA:
        raise ValueError('Unexpected diagnostics source SHA-256')
    if any(ref['input_sha256'][key] != value for key, value in hashes.items()
           if key != 'scripts/val_router_diagnostics.py'):
        raise ValueError('AP9408 input SHA-256 mismatch')
    with threadpool_limits(limits=1):
        predictions = {name: _route(name, train, assigned, cache, ref['r3_head']) for name in diag.ROUTERS}
    routers, pairs = bounds(assigned, predictions)
    check_counts(routers, reference)

    output.mkdir(parents=True, exist_ok=False)
    tables = {output / 'router_bounds.csv': routers, output / 'pairwise_bounds.csv': pairs}
    for path, table in tables.items():
        table.to_csv(path, index=False, lineterminator='\n')
    for path in (ref_manifest, ref_table, Path(__file__).resolve()):
        hashes[str(path.relative_to(ROOT))] = diag.digest(path)
    diag.write_json(output / 'manifest.json', {
        'mode': 'offline_val_diagnostic_only', 'seed': diag.SEED, 'diagnostic_threshold': diag.TAU,
        'r3_head': ref['r3_head'], 'selection_or_lock': False, 'train_assigned': len(train),
        'train_groups': train.group_id.nunique(), 'val_assigned': len(assigned),
        'val_excluded': len(excluded), 'excluded_status': excluded.status.value_counts().to_dict(),
        'test_evaluated': 0, 'routers': diag.ROUTERS, 'unordered_pairs': len(pairs),
        'ap9408_counts_verified': COUNTS,
        'bounds': 'Identification bounds [correct/N, (correct+skipped)/N] on assigned validation only. '
                  'No monotonicity or imputation. Not bootstrap confidence intervals or evidence of optimality.',
        'delta': 'accuracy(router_a) - accuracy(router_b) on the same N IDs. Same tier contributes zero '
                 'even if skipped. Distinct skipped (ID, tier) outcomes each range over {0,1}. '
                 'Count endpoints are divided by N, never by observed_n.',
        'versions': {'numpy': diag.np.__version__, 'pandas': pd.__version__, 'sklearn': diag.sklearn.__version__},
        'input_sha256': hashes, 'output_sha256': {p.name: diag.digest(p) for p in tables},
    })


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()
