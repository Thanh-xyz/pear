"""Paired group bootstrap of minimum-tier agreement on the frozen val profile only."""

import argparse
import json
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

if __package__:
    from . import val_underroute_overlap as profile
else:  # python scripts/val_tier_agreement_bootstrap.py
    import val_underroute_overlap as profile


OUTPUT = profile.PROFILE.parent / 'val-tier-agreement-bootstrap'
SEED = 42
REPLICATES = 10_000


def agreement_panel(details):
    """Validate pairing before dropping label 3; retain one observation per solvable ID."""
    ids = profile.panel(details).set_index('id')  # common metadata and unique ID-router keys
    choices = details.pivot(index='id', columns='router', values='choice').astype(str)
    labels = ids.label.astype(str)
    matches = choices.loc[labels.ne('3'), list(profile.ROUTERS)].eq(labels[labels.ne('3')], axis=0)
    if matches.empty:
        raise ValueError('No solvable IDs')
    return ids, matches.set_index(ids.loc[matches.index, 'group_id'])


def check_totals(ids, matches, rates):
    totals = rates.loc[rates.source.eq('TOTAL')].set_index('router', verify_integrity=True)
    if set(totals.index) != set(matches.columns):
        raise ValueError('Router mismatch in error_rates.csv')
    totals = totals.loc[matches.columns]
    counts = matches.sum()
    for field, expected in [('assigned_n', len(ids)), ('all_wrong_n', len(ids) - len(matches)),
                            ('solvable_denominator', len(matches)), ('exact_n', counts)]:
        if not totals[field].astype(int).eq(expected).all():
            raise ValueError(f'{field} mismatch in error_rates.csv')
    if not np.allclose(totals.exact_rate.astype(float), counts / len(matches), rtol=0, atol=1e-14):
        raise ValueError('exact_rate mismatch in error_rates.csv')
    if (len(ids), len(matches), counts['R1_tree'], counts['R3_embed']) != (475, 465, 276, 276):
        raise ValueError('Unexpected frozen val totals')


def bootstrap_rates(matches, *, seed=SEED, replicates=REPLICATES):
    """Sample G groups with replacement; every router shares all G draws per replicate."""
    groups = matches.groupby(level='group_id', sort=True)
    hits = groups.sum().to_numpy(dtype=np.int64)
    sizes = groups.size().to_numpy()
    rng = np.random.default_rng(seed)
    rates = np.empty((replicates, len(matches.columns)))
    for start in range(0, replicates, 256):
        block = rates[start:start + 256]
        draws = rng.integers(len(sizes), size=(len(block), len(sizes)))
        # Repeat whole groups with multiplicity; unequal groups change the ID denominator.
        block[:] = hits[draws].sum(axis=1) / sizes[draws].sum(axis=1, keepdims=True)
    return pd.DataFrame(rates, columns=matches.columns)


def pairwise(matches, *, seed=SEED, replicates=REPLICATES):
    samples = bootstrap_rates(matches, seed=seed, replicates=replicates)
    counts = matches.sum()
    n = len(matches)
    rows = []
    for a, b in combinations(matches.columns, 2):
        low, high = np.percentile(samples[a] - samples[b], [2.5, 97.5], method='linear')
        rows.append({
            'router_a': a, 'router_b': b, 'solvable_n': n, 'groups_n': matches.index.nunique(),
            'exact_a': counts[a], 'exact_b': counts[b],
            'agreement_a': counts[a] / n, 'agreement_b': counts[b] / n,
            'delta_a_minus_b': (counts[a] - counts[b]) / n, 'ci95_low': low, 'ci95_high': high,
        })
    return pd.DataFrame(rows)


def run(output=OUTPUT):
    details, rates, ref, hashes = profile.load_profile(profile.PROFILE)
    ids, matches = agreement_panel(details)
    check_totals(ids, matches, rates)
    pairs = pairwise(matches)
    inputs = {str((profile.PROFILE / name).relative_to(profile.ROOT)): sha
              for name, sha in hashes.items()}
    for script in (Path(__file__).resolve(), Path(profile.__file__).resolve()):
        inputs[str(script.relative_to(profile.ROOT))] = profile.digest(script.read_bytes())
    output.mkdir(parents=True, exist_ok=False)
    table = output / 'pairs.csv'
    pairs.to_csv(table, index=False)
    manifest = {
        'mode': 'offline_val_diagnostic_only', 'test_evaluated': 0, 'selection_or_lock': False,
        'routers': profile.ROUTERS, 'input_rows': len(details), 'val_assigned': len(ids),
        'val_assigned_groups': ids.group_id.nunique(), 'val_solvable': len(matches),
        'val_solvable_groups': matches.index.nunique(), 'val_all_wrong': len(ids) - len(matches),
        'val_excluded_upstream': ref['val_excluded'], 'excluded_status': ref['excluded_status'],
        'matched_error_rates_total_rows': len(matches.columns), 'pairs': len(pairs),
        'point_exact_n': matches.sum().to_dict(), 'seed': SEED, 'replicates': REPLICATES,
        'numpy': np.__version__, 'pandas': pd.__version__,
        'metric': 'Minimum-tier agreement: fraction of IDs with choice == label on labels 0-2. '
                  'Label 3 has no selectable minimum tier. Delta = agreement A minus B, not answer accuracy.',
        'bootstrap': 'Per replicate draw G sorted group_id indices with replacement (G solvable groups), '
                     'shared across routers. Divide hits by resampled ID count, including multiplicity. '
                     'Pointwise 95% percentile intervals on paired deltas (2.5, 97.5; linear).',
        'limits': 'Sampling uncertainty only, conditional on fixed val predictions. No adjustment for '
                  'missing-label bias, model fitting or multiple comparisons. No threshold selection.',
        'input_sha256': inputs, 'output_sha256': {table.name: profile.digest(table.read_bytes())},
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return pairs


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(run().to_string(index=False))
