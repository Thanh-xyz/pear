"""Offline AP9408 replay: minimum-tier errors on assigned validation IDs only."""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

import pandas as pd
from threadpoolctl import threadpool_limits

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import val_router_diagnostics as diag

OUTPUT = diag.OUTPUT.parent / 'val-router-error-profile'
REFERENCE = diag.OUTPUT / 'manifest.json'
ROUTERS = diag.OUTPUT / 'routers.csv'
DISTRIBUTION = diag.OUTPUT.parent / 'val-cascade-coverage/label_distribution.csv'
# AP9408 replay verified all non-latency output cells unchanged; only wall-clock
# p50/p95 vary (AP16005 report and test_val_router_latency_only_drift.py).
REFERENCE_SHA = '01a8548876a84144041176ebb17b62df778758280c95368c92b2d963136b5ecc'
# Current diagnostics source, independently pinned after the latency-only replay.
DIAGNOSTICS_SHA = 'cc528bd12a7efee2492def01e7e12d32d80eda16f27d03e1e50216f9f69a479b'
DISTRIBUTION_SHA = 'f80598bf51e33ef3b96f662f13f4986578740f87421f65c1776806a698d4b541'
SOURCES = ('math_vi', 'vigsm8k', 'vimathqa', 'vnhsge')
CHECKS = ('pred_local', 'pred_flash', 'pred_pro', 'min_tier_matches', 'min_tier_n',
          'assigned_n', 'all_wrong_n', 'observed_correct', 'observed_n', 'skipped_n')


def replay(name, train, panel, cache, head):
    # Same factory, fit boundary and single-question calls as AP9408 evaluate().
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


def classify(panel, choices, name, expected=None):
    """Validate the replay before deriving any errors. Never export text or gold."""
    if panel.id.duplicated().any() or not panel.split.eq('val').all():
        raise ValueError('Expected unique val IDs')
    if not panel.source.isin(SOURCES).all():
        raise ValueError('Unexpected source')
    stats = diag.summarize(panel, choices)  # checks labels, slots and choice domain
    if expected is not None:
        for field in CHECKS:
            if stats[field] != expected[field]:
                raise ValueError(f'AP9408 mismatch: {name} {field}')

    records = []
    for row, choice in zip(panel.to_dict('records'), choices):
        label = row['label']
        tier = diag.TIERS[choice]
        if label == 3:
            error = 'all_wrong'
        elif choice < label:
            error = 'under'
        elif choice == label:
            error = 'exact'
        else:
            error = 'over_pro' if tier == 'pro' else 'over_other'
        skipped = tier in row['skipped']
        records.append({
            'id': row['id'], 'group_id': row['group_id'], 'source': row['source'],
            'router': name, 'label': label, 'choice': choice, 'tier': tier,
            'error_type': error, 'correctness_status': 'skipped' if skipped else 'observed',
            'correct': row[f'correct_{tier}'],
        })
    return pd.DataFrame(records)


def aggregate(details, excluded):
    """Keep all three rows and four columns even for absent sources/classes."""
    matrices, rates = [], []
    for name, group in details.groupby('router', sort=False):
        for source in ('TOTAL', *SOURCES):
            subset = group if source == 'TOTAL' else group[group.source == source]
            missing = len(excluded) if source == 'TOTAL' else int(excluded.source.eq(source).sum())
            scope = dict(router=name, source=source, assigned_n=len(subset), excluded_n=missing)
            cells = subset.groupby(['choice', 'label']).size()
            for choice, tier in enumerate(diag.TIERS):
                counts = {f'label_{i}': int(cells.get((choice, i), 0)) for i in range(4)}
                matrices.append({**scope, 'choice': choice, 'tier': tier, **counts,
                                 'row_total': sum(counts.values())})

            values = subset.error_type.value_counts()
            counts = {key: int(values.get(key, 0)) for key in ('under', 'exact', 'over_pro', 'over_other')}
            counts['over'] = counts['over_pro'] + counts['over_other']
            n = int(subset.label.ne(3).sum())
            if counts['under'] + counts['exact'] + counts['over'] != n:
                raise ValueError('Incomplete solvable partition')
            record = dict(**scope, all_wrong_n=len(subset) - n, solvable_denominator=n)
            for key, count in counts.items():
                record[key + '_n'] = count
                record[key + '_rate'] = count / n if n else None
            rates.append(record)
    return pd.DataFrame(matrices), pd.DataFrame(rates)


def run(output=OUTPUT):
    ref = json.loads(diag.checked_bytes(REFERENCE, REFERENCE_SHA))
    baseline = pd.read_csv(io.BytesIO(diag.checked_bytes(ROUTERS, ref['output_sha256']['routers.csv'])))
    labels = pd.read_csv(io.BytesIO(diag.checked_bytes(DISTRIBUTION, DISTRIBUTION_SHA)))
    if (diag.SEED != ref['seed'] or diag.TAU != ref['diagnostic_threshold']
            or list(diag.ROUTERS) != ref['routers'] or baseline.router.tolist() != ref['routers']):
        raise ValueError('AP9408 configuration mismatch')
    train, panel, excluded, cache, paths = diag.load_inputs()
    if not excluded.source.isin(SOURCES).all():
        raise ValueError('Unexpected excluded source')
    paths.extend([REFERENCE, ROUTERS, DISTRIBUTION, Path(__file__).resolve(),
                  Path(diag.__file__).resolve(), diag.ROOT / 'scripts/cascade_val_panel.py'])
    hashes = {str(p.relative_to(diag.ROOT)): diag.digest(p) for p in paths}
    if hashes.get('scripts/val_router_diagnostics.py') != DIAGNOSTICS_SHA:
        raise ValueError('Unexpected diagnostics source SHA-256')
    for path, checksum in hashes.items():
        if (path != 'scripts/val_router_diagnostics.py'
                and checksum != ref['input_sha256'].get(path, checksum)):
            raise ValueError(f'AP9408 input mismatch: {path}')

    with threadpool_limits(limits=1):
        frames = []
        for expected in baseline.to_dict('records'):
            name = expected['router']
            choices = replay(name, train, panel, cache, ref['r3_head'])
            frames.append(classify(panel, choices, name, expected))
    details = pd.concat(frames, ignore_index=True)
    matrix, rates = aggregate(details, excluded)
    for (name, source), block in matrix.groupby(['router', 'source']):
        expected = labels[labels.source == source].sort_values('label')['count'].tolist()
        if block[[f'label_{i}' for i in range(4)]].sum().tolist() != expected:
            raise ValueError(f'Label distribution mismatch: {name} {source}')

    output.mkdir(parents=True, exist_ok=False)
    checksums = {}
    for filename, table in [('matrix.csv', matrix), ('error_rates.csv', rates), ('by_id.csv', details)]:
        # Global exclusions are context, never part of the rate denominator.
        table.assign(val_excluded_total=len(excluded), test_excluded_total=29).to_csv(
            output / filename, index=False, na_rep='null')
        checksums[filename] = diag.digest(output / filename)
    diag.write_json(output / 'manifest.json', {
        'mode': 'offline_val_diagnostic_only', 'test_evaluated': 0, 'selection_or_lock': False,
        'test_excluded_context': '29 from brief only; no test labels or metrics',
        'seed': diag.SEED, 'diagnostic_threshold': diag.TAU, 'r3_head': ref['r3_head'],
        'routers': diag.ROUTERS, 'train_assigned': len(train), 'train_groups': train.group_id.nunique(),
        'val_assigned': len(panel), 'val_solvable': int(panel.label.lt(3).sum()),
        'val_all_wrong': int(panel.label.eq(3).sum()), 'val_excluded': len(excluded),
        'excluded_status': excluded.status.value_counts().to_dict(),
        'ap9408_matched_fields': CHECKS, 'tiers_in_order': diag.TIERS,
        'interpretation': 'Rows: choice; columns: labels 0-3. All rates divide by solvable (0-2); '
                          'null if empty. Under/exact/over compare choice to label. Over_pro and '
                          'over_other (local to flash) partition over. Skipped correctness is unknown, '
                          'not wrong. Label 3 has no minimum tier. No cost inferred.',
        'cost_usd': None, 'input_sha256': hashes, 'output_sha256': checksums,
    })
    return rates


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(run()[['router', 'source', 'solvable_denominator', 'under_n', 'exact_n',
                 'over_n', 'over_pro_n', 'excluded_n']].to_string(index=False))
