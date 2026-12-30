"""Offline sensitivity of paired accuracy-bound widths to observing skipped val slots."""
from __future__ import annotations

import json
from hashlib import sha256
from io import BytesIO
from math import isclose
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'data/processed/audits/2026-12-26'
OUTPUT = AUDIT / 'val-slot-information-gain'
PROFILE = AUDIT / 'val-router-error-profile'
INVENTORY = AUDIT / 'val-missing-slot-inventory'
PAIRED = AUDIT / 'val-router-vs-baseline/paired.csv'
PINS = {
    PROFILE / 'manifest.json': 'f2319798433115bb8b481b2ff168193d4b428ee49efd19bd65073c2f43d156ed',
    PROFILE / 'by_id.csv': 'bf2a47b858d975457b1be563f1ad4e2b4a958530bc79688e434ba308bfca4eaf',
    INVENTORY / 'manifest.json': '5d791c2034417cf40a23f179ae12e1d4095e0f48fc163ca8d2c9fba566167ad4',
    INVENTORY / 'inventory.csv': '1859ed16214cd36e0398ab9473659a30850d538178a863ab0c79bb7bf95ca994',
    PAIRED: '7add59f5714b50fe4ed5e751dedac754dbc46748404eb2ea4ca3798cfe898126',
}
TIERS = ('local', 'flash', 'pro')
SCENARIOS = {'none': (), 'flash_only': ('flash',), 'pro_only': ('pro',), 'both': ('flash', 'pro')}


def _id_count(slots):
    return len({key for key, _ in slots})


def _slots(details, routers):
    """Only use routing and skip masks; no observed or imputed correctness values."""
    if (details.empty or len(set(routers)) != 5 or len(routers) != 5
            or set(details.router) != set(routers) or details.duplicated(['router', 'id']).any()):
        raise ValueError('Expected five routers and unique router/ID rows')
    for column, value in [('split', 'val'), ('status', 'assigned')]:
        if column in details and not details[column].isin([value]).all():
            raise ValueError('Expected assigned val only')
    for column in ('id', 'source', 'group_id'):
        if not all(isinstance(x, str) and x.strip() for x in details[column]):
            raise ValueError('Missing or invalid panel identity')
    panel = details[['id', 'source', 'group_id', 'label']].drop_duplicates()
    if panel.id.duplicated().any() or len(details) != len(routers) * len(panel):
        raise ValueError('Inconsistent router panels')
    if (not details.label.isin(['0', '1', '2', '3']).all()
            or not details.choice.isin(['0', '1', '2']).all()
            or not details.tier.isin(TIERS).all()
            or not details.choice.map(dict(zip('012', TIERS))).eq(details.tier).all()):
        raise ValueError('Invalid label, choice or tier')
    # Stop at first success. Label 3 means all tiers were observed, not skipped.
    skipped = details.choice.astype(int) > details.label.astype(int)
    if (not details.correctness_status.isin(['skipped', 'observed']).all()
            or not details.correctness_status.eq('skipped').equals(skipped)):
        raise ValueError('Inconsistent skip mask')
    routed = {}
    for name in routers:
        rows = details.loc[skipped & details.router.eq(name)]
        routed[name] = set(zip(rows.id, rows.tier))
    fixed = {f'B{i}': {(key, tier) for key in panel.loc[panel.label.astype(int) < i, 'id']}
             for i, tier in enumerate(TIERS)}
    return len(panel), routed, fixed


def _check_inventory(inventory, n, routed, fixed):
    ref = inventory.loc[inventory.source.eq('ALL')].set_index('policy', verify_integrity=True)
    router_union = set().union(*routed.values())
    baseline_union = set().union(*fixed.values())
    policies = {**routed, **fixed, 'routers_union': router_union, 'baselines_union': baseline_union,
                'all_union': router_union | baseline_union}
    if set(ref.index) != set(policies):
        raise ValueError('AP9964 policy mismatch')
    for name, slots in policies.items():
        counts = [n, _id_count(slots), len(slots), *(sum(t == tier for _, t in slots) for tier in TIERS)]
        if ref.loc[name, ['panel_ids', 'missing_ids', 'missing_slots', *TIERS]].tolist() != counts:
            raise ValueError(f'AP9964 inventory mismatch: {name}')


def _check_pairs(paired, table):
    ref = paired.set_index(['router', 'baseline'], verify_integrity=True)
    original = table.loc[table.scenario.eq('none')].set_index(['router', 'baseline'])
    if set(ref.index) != set(original.index):
        raise ValueError('AP9961 pair mismatch')
    for key, row in original.iterrows():
        pair = ref.loc[key]
        if (pair.assigned_n != row.assigned_n or pair.same_tier_skipped_n != row.shared_slots
                or pair.delta_upper_count - pair.delta_lower_count != row.remaining_width_count
                or not isclose(pair.delta_upper_bound - pair.delta_lower_bound,
                               row.remaining_width, rel_tol=0, abs_tol=1e-14)):
            raise ValueError(f'AP9961 paired width mismatch: {key}')


def simulate(details, routers, *, inventory=None, paired=None):
    n, routed, fixed = _slots(details, routers)
    if inventory is not None:
        _check_inventory(inventory, n, routed, fixed)
    union = set().union(*routed.values(), *fixed.values())
    rows = []
    for scenario, tiers in SCENARIOS.items():
        observed = {s for s in union if s[1] in tiers}
        observed_ids = _id_count(observed)
        for name, left in routed.items():
            for baseline, right in fixed.items():
                # A shared unknown has coefficient +1 - 1 = 0 in the paired contrast.
                relevant = left ^ right
                added = (left | right) & observed
                remaining = relevant - observed
                gain = len(relevant) - len(remaining)
                rows.append(dict(scenario=scenario, router=name, baseline=baseline, assigned_n=n,
                                 scenario_slots=len(observed), scenario_ids=observed_ids,
                                 pair_added_slots=len(added), pair_added_ids=_id_count(added),
                                 shared_slots=len(left & right), remaining_ids=_id_count(remaining),
                                 remaining_width_count=len(remaining), remaining_width=len(remaining) / n,
                                 width_reduction_count=gain, width_reduction=gain / n))
    table = pd.DataFrame(rows)
    widths = table.pivot(index=['router', 'baseline'], columns='scenario', values='remaining_width_count')
    if (not widths['both'].eq(0).all() or not (widths.flash_only + widths.pro_only).eq(widths.none).all()
            or table.width_reduction_count.lt(0).any()):
        raise ValueError('Invalid scenario widths')
    if paired is not None:
        _check_pairs(paired, table)
    return table


def run(output=OUTPUT):
    inputs = {}
    for path, expected in PINS.items():
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != expected:
            raise ValueError(f'Input SHA-256 mismatch: {path}')
        inputs[path] = raw
    meta = json.loads(inputs[PROFILE / 'manifest.json'])
    inv_meta = json.loads(inputs[INVENTORY / 'manifest.json'])
    details = pd.read_csv(BytesIO(inputs[PROFILE / 'by_id.csv']), dtype=str, keep_default_na=False,
                          usecols=lambda x: x not in ('correct', 'error_type', 'test_excluded_total'))
    if (meta['mode'] != 'offline_val_diagnostic_only' or meta['test_evaluated'] != 0
            or tuple(meta['tiers_in_order']) != TIERS or len(details) != 5 * meta['val_assigned']
            or not details.val_excluded_total.eq(str(meta['val_excluded'])).all()
            or any(meta[k] != inv_meta[k] for k in ('val_assigned', 'val_excluded'))):
        raise ValueError('Expected frozen assigned val panel')
    table = simulate(details, meta['routers'], inventory=pd.read_csv(BytesIO(inputs[INVENTORY / 'inventory.csv'])),
                     paired=pd.read_csv(BytesIO(inputs[PAIRED])))
    output.mkdir(parents=True, exist_ok=False)
    csv = output / 'information_gain.csv'
    table.to_csv(csv, index=False)
    manifest = {
        'task_id': 'AP9974', 'mode': 'offline_assigned_val_only', 'test_evaluated': 0,
        'selection_or_lock': False, 'scenarios': SCENARIOS, 'pairs': 15, 'rows': len(table),
        **{k: meta[k] for k in ('val_assigned', 'val_all_wrong', 'val_excluded', 'routers', 'tiers_in_order')},
        'baselines': {f'B{i}': tier for i, tier in enumerate(TIERS)},
        'interpretation': [
            'Frozen choices. Hypothetically resolve skipped (ID, tier) slots, not outcomes or point estimates.',
            'scenario_slots/ids count distinct additions across all policies; do not sum over pairs.',
            'pair_added_* includes shared slots. shared_slots counts original skips on both sides.',
            'remaining_width_count = unresolved symmetric difference; remaining_ids counts its distinct IDs.',
            'width_reduction_count = original minus remaining. Fractions divide by assigned IDs including label 3.',
            'Identification width of router minus baseline accuracy, not a confidence interval; may exceed one.',
        ],
        'checks': ['AP9961 shared skips and original widths (counts and fractions)',
                   'AP9964 ALL policy and union counts by tier', 'monotonicity, additivity and zero when complete'],
        'input_sha256': {str(p.relative_to(ROOT)): h for p, h in PINS.items()},
        'script_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'output_sha256': {csv.name: sha256(csv.read_bytes()).hexdigest()},
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    run()
