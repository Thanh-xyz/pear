"""Exact diagnostic loss envelopes on the exported validation error counts only."""

import hashlib
import io
import json
from fractions import Fraction
from itertools import combinations, product
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'report/results/val-router-20261226'
OUTPUT = ROOT / 'data/processed/audits/2026-12-26/val-route-loss-sensitivity'
PIN = '712f82d085bf54bc7bf8efc1c70564a1be731c867a2b67d5fa27f21c4789521f'
SOURCES = ('TOTAL', 'math_vi', 'vigsm8k', 'vimathqa', 'vnhsge')
ERRORS = ('under', 'exact', 'over_pro', 'over_other', 'over')
SCOPE = ('assigned_n', 'excluded_n', 'all_wrong_n', 'solvable_denominator')
COUNTS = (*SCOPE, *(key + '_n' for key in ERRORS))
ZERO, ONE = Fraction(0), Fraction(1)


def validate(rates, manifest):
    """Check the complete panel and disjoint source totals before fitting lines."""
    spec = manifest['outputs']['error_rates.csv']
    routers = manifest['routers']
    if list(rates) != spec['columns'] or len(rates) != spec['rows']:
        raise ValueError('Unexpected error_rates schema or row count')
    keys = list(zip(rates.router, rates.source))
    if len(set(routers)) != 5 or len(keys) != 25 or set(keys) != set(product(routers, SOURCES)):
        raise ValueError('Expected exactly one row per router/source')

    df = rates.copy()
    for col in (*COUNTS, 'val_excluded_total', 'test_excluded_total'):
        if not df[col].astype(str).str.fullmatch('[0-9]+').all():
            raise ValueError(f'Invalid count: {col}')
        df[col] = df[col].astype(int)
    if (df.solvable_denominator <= 0).any():
        raise ValueError('No loss defined for zero denominator')
    if not ((df.under_n + df.exact_n + df.over_n == df.solvable_denominator)
            & (df.over_pro_n + df.over_other_n == df.over_n)
            & (df.all_wrong_n + df.solvable_denominator == df.assigned_n)
            & (df.val_excluded_total == manifest['val_excluded'])
            & (df.test_excluded_total == manifest['test_excluded_plan_only'])).all():
        raise ValueError('Inconsistent count partition or exclusions')
    for key in ERRORS:
        # Sanity check exported decimals only. No decimal enters the geometry.
        rate = df[key + '_n'] / df.solvable_denominator
        if not (df[key + '_rate'].astype(float) - rate).abs().le(1e-14).all():
            raise ValueError(f'Inconsistent rate: {key}')
    if len(df[['source', *SCOPE]].drop_duplicates()) != len(SOURCES):
        raise ValueError('Different panels across routers')
    total = df[df.source == 'TOTAL'].set_index('router')
    sums = df[df.source != 'TOTAL'].groupby('router')[list(COUNTS)].sum()
    if not total.loc[sums.index, list(COUNTS)].equals(sums):
        raise ValueError('Source counts do not sum to TOTAL')
    expected = [manifest[k] for k in ('val_assigned', 'val_excluded', 'val_all_wrong', 'val_solvable')]
    if total.iloc[0][list(SCOPE)].tolist() != expected or sum(expected[:2]) != manifest['val_n']:
        raise ValueError('Unexpected validation totals')
    return df


def envelope(counts, n):
    """Return closed winning intervals (None if empty), pair relations and direct checks.

    counts maps router -> (under, over). All lines share a positive denominator,
    so each pair restricts the two candidate intervals by opposite half-lines.
    """
    if n <= 0 or not counts:
        raise ValueError('Need routers and a positive denominator')
    lo = dict.fromkeys(counts, ZERO)
    hi = dict.fromkeys(counts, ONE)
    pairs = []
    points = {ZERO, ONE}
    for a, b in combinations(counts, 2):
        ua, oa = counts[a]
        ub, ob = counts[b]
        slope = (ua - oa) - (ub - ob)
        w = None
        if not slope:
            relation = 'coincident' if oa == ob else 'parallel'
            if oa != ob:
                hi[a if oa > ob else b] = -ONE
        else:
            cross = Fraction(ob - oa, slope)
            # Higher slope wins on the left, lower slope on the right.
            left, right = (a, b) if slope > 0 else (b, a)
            hi[left] = min(hi[left], cross)
            lo[right] = max(lo[right], cross)
            relation = 'outside'
            if ZERO <= cross <= ONE:
                relation = 'point'
                w = cross
                points.add(w)
        pairs.append(dict(router_a=a, router_b=b, under_a=ua, over_a=oa,
                          under_b=ub, over_b=ob, relation=relation, w=w))

    wins = {r: (lo[r], hi[r]) if lo[r] <= hi[r] else None for r in counts}
    boundaries = sorted({ZERO, ONE} | {v for interval in wins.values() if interval for v in interval})
    checks = {Fraction(1, 2), *points, *boundaries}
    for edges in (sorted(points), boundaries):
        checks.update((l + h) / 2 for l, h in zip(edges, edges[1:]))
    checks.update((l + h) / 2 for l, h in zip(lo.values(), hi.values()) if l <= h)
    direct = {}
    for w in sorted(checks):
        loss = {r: w * Fraction(u, n) + (1 - w) * Fraction(o, n) for r, (u, o) in counts.items()}
        best = min(loss.values())
        winners = [r for r in counts if loss[r] == best]
        if winners != [r for r in counts if lo[r] <= w <= hi[r]]:
            raise ValueError(f'Envelope disagrees with direct losses at w={w}')
        direct[w] = dict(winners='|'.join(winners), tie_n=len(winners), min_loss=best)
    return wins, pairs, boundaries, direct


def summarize(df):
    tables = {k: [] for k in ('intervals', 'intersections', 'segments', 'checks')}
    for source in SOURCES:
        group = df[df.source == source]
        scope = dict(source=source, **{k: int(group.iloc[0][k]) for k in SCOPE})
        counts = {row.router: (row.under_n, row.over_n) for row in group.itertuples()}
        n = scope['solvable_denominator']
        wins, pairs, boundaries, direct = envelope(counts, n)
        for router, (u, o) in counts.items():
            interval = wins[router]
            l, h = interval or (None, None)
            tables['intervals'].append(dict(**scope, router=router, under_n=u, exact_n=n-u-o,
                over_n=o, under_rate=Fraction(u, n), over_rate=Fraction(o, n),
                optimal=interval is not None, w_min=l, w_max=h))
        for pair in pairs:
            a, b = pair['router_a'], pair['router_b']
            overlap = None
            if wins[a] and wins[b]:
                l, h = max(wins[a][0], wins[b][0]), min(wins[a][1], wins[b][1])
                if l <= h:
                    overlap = (l, h)
            l, h = overlap or (None, None)
            tables['intersections'].append(dict(**scope, **pair, optimal_tie=overlap is not None,
                                                  tie_min=l, tie_max=h))
        for i, l in enumerate(boundaries):
            if i:
                prev = boundaries[i - 1]
                mid = (prev + l) / 2
                tables['segments'].append(dict(**scope, kind='open', w_left=prev, w_right=l,
                                               w_checked=mid, **direct[mid]))
            tables['segments'].append(dict(**scope, kind='point', w_left=l, w_right=l,
                                           w_checked=l, **direct[l]))
        for w, result in direct.items():
            tables['checks'].append(dict(**scope, w=w, **result))
    return {key + '.csv': pd.DataFrame(rows) for key, rows in tables.items()}


def run(output=OUTPUT, profile=PROFILE):
    raw = (profile / 'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError('Source manifest SHA-256 mismatch')
    ref = json.loads(raw)
    raw = (profile / 'error_rates.csv').read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != ref['outputs']['error_rates.csv']['sha256']:
        raise ValueError('error_rates.csv SHA-256 mismatch')
    rates = pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False)
    tables = summarize(validate(rates, ref))
    output.mkdir(parents=True, exist_ok=False)
    hashes = {}
    for name, table in tables.items():
        path = output / name
        table.to_csv(path, index=False, na_rep='null')
        hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = dict(
        task='AP9982', mode='offline_val_diagnostic_only', profile=str(PROFILE.relative_to(ROOT)),
        input_sha256={'manifest.json': PIN, 'error_rates.csv': digest}, output_sha256=hashes,
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        rows={name: len(table) for name, table in tables.items()},
        **{k: ref[k] for k in ('routers', 'val_n', 'val_assigned', 'val_solvable', 'val_all_wrong',
                               'val_excluded', 'excluded_status', 'review')},
        loss='L(w)=(w*under_n+(1-w)*over_n)/solvable_denominator, 0<=w<=1. Exact tier match '
             'has loss 0. Equal weight per ID; tier distance ignored. Fractions are exact.',
        scope='Only labels 0-2. Label 3 has no minimum tier; excluded IDs are outside assigned. '
              'TOTAL pools counts, not a source average. Never add TOTAL to sources.',
        intervals='Closed [w_min,w_max], including ties. null bounds mean never optimal.',
        intersections='All pairs; w only for point crossings in [0,1]. Coincident lines tie '
                      'throughout. tie_min/max give only jointly optimal weights (closed).',
        segments='Open intervals and singleton boundaries; winners separated by |. tie_n counts '
                 'minimizers. min_loss evaluated only at w_checked.',
        checks='Direct exact minima and full winner sets verified at 0, 1/2, 1, all crossings, '
               'and midpoints of crossing cells, optimal segments and winning intervals.',
        interpretation='Sensitivity only. No money, accuracy or deployment threshold inferred; '
                       'no selection, policy recommendation or val_lock change.',
        cost_usd=None, accuracy=None, deployment_threshold=None, selection_or_lock=False,
        val_lock_changed=False, test_evaluated=0,
    )
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    run()
