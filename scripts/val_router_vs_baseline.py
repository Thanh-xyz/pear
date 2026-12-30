"""Paired router minus always-tier accuracy bounds on the frozen assigned val panel."""
from __future__ import annotations

import json
import sys
from hashlib import sha256
from io import BytesIO
from math import isclose
from pathlib import Path

import pandas as pd

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import val_tier_ablation as val

OUTPUT = val.AUDIT / 'val-router-vs-baseline'
BASELINES = val.AUDIT / 'val-baseline-bounds/baseline_bounds.csv'
BASELINE_SHA = '3401057580d3a0ce6934ff62700e4437324e2f859a91c588104763587a241377'


def _check_margin(ref, n, wins, missing, **fields):
    expected = dict(observed_correct=wins, observed_n=n - missing, **fields)
    if (any(ref[k] != v for k, v in expected.items())
            or not isclose(ref.lower_bound, wins / n, rel_tol=0, abs_tol=1e-14)
            or not isclose(ref.upper_bound, (wins + missing) / n, rel_tol=0, abs_tol=1e-14)):
        raise ValueError(f'Marginal bounds mismatch: {ref.name}')


def analyze(details, router_bounds, baseline_bounds, routers, n=val.N):
    """Cross-check both margins; only identical skipped (ID, tier) slots cancel."""
    rref = router_bounds.set_index('router', verify_integrity=True)
    bref = baseline_bounds.set_index('baseline', verify_integrity=True)
    if (n <= 0 or len(routers) != 5 or len(set(routers)) != 5
            or set(routers) != set(rref.index) or set(details.router) != set(routers)
            or set(bref.index) != {'B0', 'B1', 'B2'}):
        raise ValueError('Expected five fixed routers and B0–B2')
    for col, value in [('split', 'val'), ('status', 'assigned')]:
        if col in details and not details[col].isin([value]).all():
            raise ValueError('Expected assigned val only')
    if any(not details[k].isin([str(v)]).all() for k, v in val.EXCLUSIONS.items()):
        raise ValueError('Exclusion mismatch')

    panel = None
    baselines = {}
    rows = []
    for name in routers:
        block = details.loc[details.router.eq(name)]
        if (len(block) != n or not block.id.is_unique
                or not all(isinstance(x, str) and x.strip() for x in block.id)):
            raise ValueError('Invalid panel size, missing or duplicate ID')
        current = block.set_index('id')[['group_id', 'source', 'label']].sort_index()
        if panel is not None and not current.equals(panel):
            raise ValueError('Panel ID, group, source or label mismatch')

        # Reuse AP9701 validation of label/choice/tier and nullable observed outcomes.
        stats, _, _ = val.compare_router(block)
        missing = {(r.id, r.tier) for r in block.itertuples() if r.correctness_status == 'skipped'}
        wins = stats['observed_correct']
        _check_margin(rref.loc[name], n, wins, len(missing), assigned_n=n, skipped_n=len(missing),
                      **{f'pred_{tier}': stats[f'pred_{tier}'] for tier in val.TIERS})

        if panel is None:
            panel = current
            for i, tier in enumerate(val.TIERS):
                key = f'B{i}'
                slots = {idx: val.OUTCOMES[label][i] for idx, label in panel.label.items()}
                correct = sum(value is True for value in slots.values())
                skipped = {(idx, tier) for idx, value in slots.items() if value is None}
                _check_margin(bref.loc[key], n, correct, len(skipped), tier=tier, panel_n=n,
                              unobserved=len(skipped), observed_wrong=n - correct - len(skipped))
                baselines[key] = tier, correct, skipped

        for key, (tier, correct, skipped) in baselines.items():
            fixed = wins - correct
            lower = fixed - len(skipped - missing)
            upper = fixed + len(missing - skipped)
            rows.append(dict(router=name, baseline=key, assigned_n=n,
                             same_tier_n=stats[f'pred_{tier}'],
                             same_tier_skipped_n=len(missing & skipped),
                             delta_lower_count=lower, delta_upper_count=upper,
                             delta_lower_bound=lower / n, delta_upper_bound=upper / n))
    return pd.DataFrame(rows)


def run(output=OUTPUT):
    meta, details, router_bounds = val.load_inputs()
    baseline_bounds = pd.read_csv(BytesIO(val.checked_bytes(BASELINES, BASELINE_SHA)))
    pairs = analyze(details, router_bounds, baseline_bounds, meta['routers'])
    output.mkdir(parents=True, exist_ok=False)
    csv = output / 'paired.csv'
    pairs.to_csv(csv, index=False)
    pins = {**val.PINS, BASELINES: BASELINE_SHA, Path(val.__file__): sha256(Path(val.__file__).read_bytes()).hexdigest()}
    manifest = {
        'task_id': 'AP9961', 'mode': 'offline_assigned_val_only', 'test_evaluated': 0,
        'selection_or_lock': False, 'val_assigned': val.N, 'pairs': len(pairs),
        **{k: meta[k] for k in ('routers', 'seed', 'diagnostic_threshold', 'tiers_in_order',
                                'val_all_wrong', 'val_excluded', 'excluded_status')},
        'baselines': {f'B{i}': tier for i, tier in enumerate(val.TIERS)},
        'interpretation': 'Router minus baseline, counts and fractions of all assigned val IDs '
                          'including label 3. Shared skipped (ID, tier) cancels; other skipped '
                          'outcomes are unknown binary values. Identification bounds, not CIs.',
        'checks': 'Frozen choices; same ID/group/source/label; both marginal counts and bounds.',
        'cost_usd': None, 'apgr': None, 'cpt': None,
        'input_sha256': {str(p.relative_to(val.ROOT)): h for p, h in pins.items()},
        'script_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'output_sha256': {csv.name: sha256(csv.read_bytes()).hexdigest()},
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    run()
