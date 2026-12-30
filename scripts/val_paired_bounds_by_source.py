"""AP9973: decompose AP9961 paired accuracy bounds on assigned val, by source."""
from __future__ import annotations

import json
from hashlib import sha256
from io import BytesIO
from math import isclose
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / 'data/processed/audits/2026-12-26'
OUTPUT = AUDIT / 'val-paired-bounds-by-source'
PROFILE = AUDIT / 'val-router-error-profile'
REFERENCE = AUDIT / 'val-router-vs-baseline'
REFERENCE_SHA = 'bc9d05d33c0e56cedfef159c6072a9a41bc3e5c5906f4fb4861e1445d5dae6b2'
TIERS = ('local', 'flash', 'pro')
PAIR = ['router', 'baseline']
COUNTS = ['assigned_n', 'same_tier_n', 'same_tier_skipped_n',
          'delta_lower_count', 'delta_upper_count']


def _validate(details, routers, n):
    if (n <= 0 or len(routers) != 5 or len(set(routers)) != 5
            or set(details.router) != set(routers)):
        raise ValueError('Expected five fixed routers')
    for key, value in [('split', 'val'), ('status', 'assigned')]:
        if key in details and not details[key].isin([value]).all():
            raise ValueError('Expected assigned val only')
    for key in ('id', 'group_id', 'source'):
        if not all(isinstance(x, str) and x.strip() for x in details[key]):
            raise ValueError(f'Invalid {key}')
    if (details.duplicated(['router', 'id']).any() or len(details) != n * len(routers)
            or details.id.nunique() != n or details.source.nunique() != 4):
        raise ValueError('Expected complete router × ID panel and four sources')
    if len(details[['id', 'source', 'group_id', 'label']].drop_duplicates()) != n:
        raise ValueError('Inconsistent source, group or label across routers')
    if not details.label.isin(list('0123')).all() or not details.choice.isin(list('012')).all():
        raise ValueError('Invalid label or choice')
    label, choice = details.label.astype(int), details.choice.astype(int)
    # Label 3 means all tiers failed. For labels 0–2, later tiers were not run.
    skipped = choice > label
    expected = pd.Series('False', index=details.index)
    expected.loc[choice == label] = 'True'
    expected.loc[skipped] = 'null'
    if (not details.tier.eq(choice.map(dict(enumerate(TIERS)))).fillna(False).all()
            or not details.correct.eq(expected).fillna(False).all()
            or not details.correctness_status.eq(skipped.map({True: 'skipped', False: 'observed'}))
            .fillna(False).all()):
        raise ValueError('Tier or nullable outcome inconsistent with cascade')
    return label, choice


def _reconcile(rows, totals):
    summed = rows.groupby(PAIR)[COUNTS].sum()
    ref = totals.set_index(PAIR, verify_integrity=True)
    if set(ref.index) != set(summed.index):
        raise ValueError('Missing or unexpected AP9961 pair')
    ref = ref.loc[summed.index]
    if ref[COUNTS].isna().any().any() or not summed.eq(ref[COUNTS]).all().all():
        raise ValueError('AP9961 count mismatch')
    for edge in ('lower', 'upper'):
        rates = summed[f'delta_{edge}_count'] / summed.assigned_n
        if not all(isclose(a, b, rel_tol=0, abs_tol=1e-14)
                   for a, b in zip(rates, ref[f'delta_{edge}_bound'])):
            raise ValueError('AP9961 bound mismatch')


def analyze(details, totals, routers, n=475):
    details = details.reset_index(drop=True)
    label, choice = _validate(details, routers, n)
    blocks = []
    for i in range(len(TIERS)):
        same = choice == i
        # Difference of observed successes. An unobserved slot expands one
        # endpoint only if the other policy did not choose that same slot.
        fixed = (choice == label).astype(int) - (label == i).astype(int)
        block = details[['router', 'source']].assign(
            baseline=f'B{i}', assigned_n=1, same_tier_n=same,
            same_tier_skipped_n=same & (choice > label),
            delta_lower_count=fixed - ((i > label) & ~same).astype(int),
            delta_upper_count=fixed + ((choice > label) & ~same).astype(int),
        )
        blocks.append(block.groupby(PAIR + ['source'], as_index=False)[COUNTS].sum())
    rows = pd.concat(blocks, ignore_index=True).sort_values(PAIR + ['source'], ignore_index=True)
    _reconcile(rows, totals)
    rows['delta_lower_bound'] = rows.delta_lower_count / rows.assigned_n
    rows['delta_upper_bound'] = rows.delta_upper_count / rows.assigned_n
    rows['delta_width_count'] = rows.delta_upper_count - rows.delta_lower_count
    rows['delta_width'] = rows.delta_width_count / rows.assigned_n
    rows['width_contribution'] = rows.delta_width_count / n
    return rows


def run(output=OUTPUT):
    pins = {}

    def checked(path, expected):
        data = path.read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f'SHA-256 mismatch: {path.name}')
        pins[str(path.relative_to(ROOT))] = expected
        return data

    ref = json.loads(checked(REFERENCE / 'manifest.json', REFERENCE_SHA))
    # AP9961 pins both the profile and its by-ID choices. Parse only verified bytes.
    def profile_file(name):
        path = PROFILE / name
        return checked(path, ref['input_sha256'][str(path.relative_to(ROOT))])

    meta = json.loads(profile_file('manifest.json'))
    details = pd.read_csv(BytesIO(profile_file('by_id.csv')), dtype=str, keep_default_na=False)
    totals = pd.read_csv(BytesIO(checked(REFERENCE / 'paired.csv', ref['output_sha256']['paired.csv'])))
    if (meta['routers'] != ref['routers'] or meta['tiers_in_order'] != list(TIERS)
            or meta['val_assigned'] != ref['val_assigned'] or meta['test_evaluated'] != 0
            or ref['baselines'] != {f'B{i}': t for i, t in enumerate(TIERS)}):
        raise ValueError('Incompatible val manifests')
    rows = analyze(details, totals, ref['routers'], ref['val_assigned'])
    sources = details.drop_duplicates('id').groupby('source').size().to_dict()
    output.mkdir(parents=True, exist_ok=False)
    csv = output / 'paired_by_source.csv'
    rows.to_csv(csv, index=False)
    manifest = {
        'task_id': 'AP9973', 'mode': 'offline_assigned_val_only', 'test_evaluated': 0,
        'selection_or_lock': False, 'router_selected': False, 'threshold_selected': False,
        **{k: ref[k] for k in ('routers', 'baselines', 'val_assigned', 'val_all_wrong',
                               'val_excluded', 'excluded_status', 'seed', 'diagnostic_threshold')},
        'source_id_counts': sources, 'input_rows': len(details), 'output_rows': len(rows),
        'ap9961_pairs_reconciled': len(totals), 'summed_fields': COUNTS,
        'interpretation': 'Router minus baseline identification bounds, not point estimates or CIs. '
                          'Include label 3. Shared skipped slots cancel; other skipped slots are unknown. '
                          'delta_width = width count / source IDs; width_contribution = width count / '
                          'all assigned IDs, additive within each pair. Width can exceed 1.',
        'input_sha256': pins, 'script_sha256': sha256(Path(__file__).read_bytes()).hexdigest(),
        'output_sha256': {csv.name: sha256(csv.read_bytes()).hexdigest()},
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return rows


if __name__ == '__main__':
    run()
