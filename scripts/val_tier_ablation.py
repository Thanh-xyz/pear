"""Offline assigned-val counterfactual: replace AP9603 local choices with Flash."""
from __future__ import annotations

import argparse
import json
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'data/processed/audits/2026-12-26'
OUTPUT = AUDIT / 'val-tier-ablation'
PROFILE = AUDIT / 'val-router-error-profile/manifest.json'
DETAILS = PROFILE.with_name('by_id.csv')
BOUNDS = AUDIT / 'val-router-bounds/router_bounds.csv'
PINS = {
    PROFILE: 'f2319798433115bb8b481b2ff168193d4b428ee49efd19bd65073c2f43d156ed',
    DETAILS: 'bf2a47b858d975457b1be563f1ad4e2b4a958530bc79688e434ba308bfca4eaf',
    BOUNDS: '1bbc7c1ab3aed00389ed3c6f5dd74df68554d4a2d8f4e393f64ed4531dde937a',
}
N = 475
EXCLUSIONS = {'val_excluded_total': 18, 'test_excluded_total': 29}
TIERS = ('local', 'flash', 'pro')
# Assigned cascade contract (_validate_val_label): stop at the first success.
# None is a skipped slot, not a failure. Label 3 has three observed failures.
OUTCOMES = {'0': (True, None, None), '1': (False, True, None),
            '2': (False, False, True), '3': (False, False, False)}
COUNTS = ('assigned_n', 'pred_local', 'pred_flash', 'pred_pro',
          'observed_correct', 'observed_n', 'skipped_n')
COST = {'cost_usd': None, 'cost_savings_rate': None,
        'cost_reason': 'No verified per-call usage and pricing for both policies'}


def checked_bytes(path, expected):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f'SHA-256 mismatch: {path.name}')
    return raw


def load_inputs():
    raw = {p: checked_bytes(p, digest) for p, digest in PINS.items()}
    meta = json.loads(raw[PROFILE])
    if (meta['output_sha256']['by_id.csv'] != PINS[DETAILS]
            or meta['mode'] != 'offline_val_diagnostic_only' or meta['test_evaluated'] != 0
            or meta['val_assigned'] != N or meta['val_excluded'] != EXCLUSIONS['val_excluded_total']
            or meta['seed'] != 42 or meta['diagnostic_threshold'] != 0.5
            or tuple(meta['tiers_in_order']) != TIERS):
        raise ValueError('AP9603 provenance mismatch')
    details = pd.read_csv(BytesIO(raw[DETAILS]), dtype=str, keep_default_na=False)
    return meta, details, pd.read_csv(BytesIO(raw[BOUNDS]))


def compare_router(block):
    """Return both policies and their paired three-minus-two accuracy bounds."""
    n = len(block)
    if not n or block.id.duplicated().any() or not block.id.str.strip().all():
        raise ValueError('Empty or duplicate ID')
    correct = skipped = moved = flash_unknown = flash_wins = 0
    for row in block.itertuples(index=False):
        if (row.label not in OUTCOMES or row.choice not in ('0', '1', '2')
                or TIERS[int(row.choice)] != row.tier):
            raise ValueError('Invalid assigned label or choice')
        slots = OUTCOMES[row.label]
        selected = slots[int(row.choice)]
        status = 'skipped' if selected is None else 'observed'
        if (row.correctness_status != status
                or row.correct != ('null' if selected is None else str(selected))):
            raise ValueError('AP9603 outcome mismatch')
        correct += selected is True
        skipped += selected is None
        if row.tier == 'local':
            moved += 1
            flash_unknown += slots[1] is None  # Local succeeded; Flash could tie or lose.
            flash_wins += slots[1] is True     # Local failed; Flash succeeded.

    def policy(name, local, wins, missing):
        return dict(policy=name, assigned_n=n, pred_local=local,
                    pred_flash=n - local - pro, pred_pro=pro, cloud_calls=n - local,
                    cloud_calls_per_assigned=(n - local) / n, observed_correct=wins,
                    observed_n=n - missing, skipped_n=missing,
                    lower_bound=wins / n, upper_bound=(wins + missing) / n, **COST)

    pro = int(block.tier.eq('pro').sum())
    three = policy('three_tier', moved, correct, skipped)
    two = policy('local_to_flash', 0, correct - flash_unknown + flash_wins, skipped + flash_unknown)
    # Shared skipped outcomes cancel; local and Flash both fail on labels 2 and 3.
    lower, upper = -flash_wins, flash_unknown - flash_wins
    paired = dict(assigned_n=n, same_tier_n=n - moved, same_tier_skipped_n=skipped,
                  moved_flash_skipped_n=flash_unknown, moved_flash_correct_n=flash_wins,
                  cloud_calls_three=three['cloud_calls'], cloud_calls_two=two['cloud_calls'],
                  cloud_calls_avoided=moved, avoided_rate_of_two=moved / two['cloud_calls'],
                  delta_lower_count=lower, delta_upper_count=upper,
                  delta_lower_bound=lower / n, delta_upper_bound=upper / n, **COST)
    return three, two, paired


def analyze(details, reference, routers):
    if (len(routers) != 5 or len(set(routers)) != 5 or set(details.router) != set(routers)
            or reference.router.duplicated().any() or set(reference.router) != set(routers)):
        raise ValueError('Expected five AP9603 routers matching AP9602')
    if any(not details[k].eq(str(v)).all() for k, v in EXCLUSIONS.items()):
        raise ValueError('Exclusion mismatch')
    expected = reference.set_index('router')
    identity = None
    policies, pairs = [], []
    for name in routers:
        block = details.loc[details.router.eq(name)]
        if len(block) != N:
            raise ValueError('Expected 475 assigned val IDs per router')
        three, two, paired = compare_router(block)
        current = block.set_index('id')[['group_id', 'source', 'label']].sort_index()
        if identity is not None and not current.equals(identity):
            raise ValueError('Unmatched ID or label provenance')
        identity = current
        if any(three[k] != expected.at[name, k] for k in COUNTS):
            raise ValueError(f'AP9602 counts mismatch: {name}')
        context = {'router': name, **EXCLUSIONS}
        policies.extend([{**context, **three}, {**context, **two}])
        pairs.append({**context, **paired})
    return pd.DataFrame(policies), pd.DataFrame(pairs)


def run(output=OUTPUT):
    meta, details, reference = load_inputs()
    policies, pairs = analyze(details, reference, meta['routers'])
    output.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for name, table in [('policies.csv', policies), ('paired.csv', pairs)]:
        path = output / name
        table.to_csv(path, index=False, na_rep='null')
        hashes[name] = sha256(path.read_bytes()).hexdigest()
    manifest = {
        'task_id': 'AP9701', 'mode': 'offline_assigned_val_only', 'test_evaluated': 0,
        'val_assigned': N, **EXCLUSIONS, 'excluded_status': meta['excluded_status'],
        'test_excluded_context': meta['test_excluded_context'], 'routers': meta['routers'],
        'seed': meta['seed'], 'diagnostic_threshold': meta['diagnostic_threshold'],
        'rule': 'Frozen AP9603 choices: local -> Flash only. Not a separately optimized '
                'two-tier router. No fitting, threshold change or selection.',
        'checks': 'Same ID/group/source/label across routers; AP9602: ' + ', '.join(COUNTS),
        'calls': 'One nominal cloud call per Flash or Pro choice, not retries or measured traffic. '
                 'avoided_rate_of_two = (two - three) / two, where two = 475 cloud calls.',
        'accuracy': 'Three minus two, divided by 475 including label 3. Unchanged tiers cancel '
                    'even if skipped. Moved labels: 0 gives [0,1] (Flash skipped); 1 gives -1; '
                    '2 and 3 give 0. Identification bounds, not confidence intervals.',
        **COST, 'input_sha256': {str(p.relative_to(ROOT)): h for p, h in PINS.items()},
        'script_sha256': sha256(Path(__file__).read_bytes()).hexdigest(), 'output_sha256': hashes,
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return pairs


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=OUTPUT)
    print(run(parser.parse_args().output).to_string(index=False))
