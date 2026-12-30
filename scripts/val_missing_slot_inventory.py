"""Count distinct skipped (val ID, tier) outcomes for fixed policies, offline."""
from __future__ import annotations

import json
import sys
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pandas as pd

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import val_tier_ablation as profile


OUTPUT = profile.AUDIT / 'val-missing-slot-inventory'
BASELINE = profile.AUDIT / 'val-baseline-bounds/baseline_bounds.csv'
BASELINE_SHA = '3401057580d3a0ce6934ff62700e4437324e2f859a91c588104763587a241377'
BASELINES = dict(zip(('B0', 'B1', 'B2'), profile.TIERS, strict=True))


def inventory(details, router_bounds, baseline_bounds, routers):
    """Return only aggregate rows. Each policy selects one tier per panel ID."""
    if (len(routers) != 5 or len(set(routers)) != 5 or set(details.router) != set(routers)
            or router_bounds.router.duplicated().any() or set(router_bounds.router) != set(routers)):
        raise ValueError('Expected the five profile routers exactly once in bounds')
    if (baseline_bounds.baseline.duplicated().any()
            or baseline_bounds.set_index('baseline').tier.to_dict() != BASELINES):
        raise ValueError('Invalid baseline tier mapping')
    if details.duplicated(['router', 'id']).any():
        raise ValueError('Duplicate router/ID')
    if (details[['id', 'source', 'group_id']].isna().any().any()
            or not details.source.str.strip().all() or details.source.eq('ALL').any()):
        raise ValueError('Missing identity or invalid source')
    panel = details[['id', 'source', 'group_id', 'label']].drop_duplicates()
    if panel.id.duplicated().any() or len(details) != len(routers) * len(panel):
        raise ValueError('Unmatched ID, source, group or label across routers')

    expected = router_bounds.set_index('router')
    router_slots = {}
    for name in routers:
        block = details.loc[details.router.eq(name)]
        # Validates choice -> tier and skipped/null vs observed outcomes by label.
        original, _, _ = profile.compare_router(block)
        if any(original[k] != expected.at[name, k] for k in profile.COUNTS):
            raise ValueError(f'Router counts mismatch: {name}')
        skipped = block.loc[block.correctness_status.eq('skipped')]
        router_slots[name] = set(zip(skipped.id, skipped.tier))
        if len(router_slots[name]) != expected.at[name, 'skipped_n']:
            raise ValueError(f'Router skipped_n mismatch: {name}')

    bounds = baseline_bounds.set_index('baseline')
    baseline_slots = {}
    for i, (name, tier) in enumerate(BASELINES.items()):
        slots = {(row.id, tier) for row in panel.itertuples(index=False)
                 if profile.OUTCOMES[row.label][i] is None}
        if (bounds.at[name, 'panel_n'] != len(panel)
                or bounds.at[name, 'unobserved'] != len(slots)
                or bounds.at[name, 'observed_n'] != len(panel) - len(slots)):
            raise ValueError(f'Baseline counts mismatch: {name}')
        baseline_slots[name] = slots

    routers_union = set().union(*router_slots.values())
    baselines_union = set().union(*baseline_slots.values())
    # The three constant policies exhaust the tiers, including both skips on label 0.
    if not routers_union <= baselines_union:
        raise ValueError('Router slots outside baseline union')
    policies = {**router_slots, **baseline_slots, 'routers_union': routers_union,
                'baselines_union': baselines_union, 'all_union': routers_union | baselines_union}
    sources = {'ALL': set(panel.id)}
    sources.update({source: set(group.id) for source, group in panel.groupby('source')})
    rows = []
    for policy, slots in policies.items():
        for source, ids in sources.items():
            subset = {(key, tier) for key, tier in slots if key in ids}
            rows.append(dict(policy=policy, source=source, panel_ids=len(ids),
                             missing_ids=len({key for key, _ in subset}), missing_slots=len(subset),
                             **{tier: sum(t == tier for _, t in subset) for tier in profile.TIERS}))
    return pd.DataFrame(rows)


def run(output=OUTPUT):
    meta, details, reference = profile.load_inputs()
    raw = profile.checked_bytes(BASELINE, BASELINE_SHA)
    baselines = pd.read_csv(BytesIO(raw))
    if (len(details) != len(meta['routers']) * meta['val_assigned']
            or not details.val_excluded_total.eq(str(meta['val_excluded'])).all()):
        raise ValueError('Assigned val panel size or exclusions mismatch')
    table = inventory(details, reference, baselines, meta['routers'])
    output.mkdir(parents=True, exist_ok=False)
    path = output / 'inventory.csv'
    table.to_csv(path, index=False)
    inputs = {**profile.PINS, BASELINE: BASELINE_SHA}
    manifest = {
        'input_sha256': {str(p.relative_to(profile.ROOT)): h for p, h in inputs.items()},
        'output_sha256': {path.name: sha256(path.read_bytes()).hexdigest()},
        'val_assigned': meta['val_assigned'], 'val_excluded': meta['val_excluded'],
        'assumptions': [
            'Fixed assigned-val choices only; B0/B1/B2 always select local/flash/pro.',
            'First success stops the cascade: 0 skips flash and pro, 1 skips pro, 2 and 3 skip none.',
            'Skipped outcomes are unknown, not errors. Usage and cost are unknown.',
            'One slot per distinct (ID, tier), shared across policies. ALL pools sources.',
            'Tier columns count missing slots; missing_ids counts IDs with at least one missing slot.',
        ],
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    run()
