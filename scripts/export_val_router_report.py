"""Package only the five pinned aggregate validation tables, without inference."""
import hashlib
import io
import json
from itertools import combinations
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
AUDIT = Path('data/processed/audits/2026-12-26')
OUTPUT = ROOT / 'report/results/val-router-20261226'
SOURCES = {
    'val-router-diagnostics': ('AP9408', '01a8548876a84144041176ebb17b62df778758280c95368c92b2d963136b5ecc',
                               ('routers.csv',)),
    'val-router-bounds': ('AP9602', 'f15fc081b1241d2c6f304f13a8cc0a7c99657adf9e401b4a7df13a42c75d2475',
                          ('router_bounds.csv', 'pairwise_bounds.csv')),
    'val-router-error-profile': ('AP9603', 'f2319798433115bb8b481b2ff168193d4b428ee49efd19bd65073c2f43d156ed',
                                 ('matrix.csv', 'error_rates.csv')),
}
TIERS = ('local', 'flash', 'pro')
PANELS = {'TOTAL': (475, 18), 'math_vi': (131, 17), 'vigsm8k': (165, 0),
          'vimathqa': (148, 0), 'vnhsge': (31, 1)}


def check(condition, field):
    if not condition:
        raise ValueError(f'Inconsistent router report: {field}')


def profile(matrix, rates, router):
    parts = []
    for source, (assigned, excluded) in PANELS.items():
        rows = matrix.loc[router, source].sort_index()
        rate = rates.loc[router, source]
        check(list(rows.index) == [0, 1, 2] and tuple(rows.tier) == TIERS, 'choice')
        for key, value in [('assigned_n', assigned), ('excluded_n', excluded),
                           ('val_excluded_total', 18), ('test_excluded_total', 29)]:
            check(rate[key] == value and rows[key].eq(value).all(), key)
        cells = rows[[f'label_{i}' for i in range(4)]].to_numpy()
        check(cells.dtype.kind == 'i' and cells.min() >= 0 and cells.sum() == assigned
              and rows.row_total.eq(cells.sum(axis=1)).all(), 'matrix totals')
        wrong = cells[:, 3].sum()
        n = assigned - wrong
        check(rate.all_wrong_n == wrong and rate.solvable_denominator == n, 'solvable')
        exact = cells.trace()
        pro = cells[2, :2].sum()
        other = cells[1, 0]
        counts = dict(exact=exact, over_pro=pro, over_other=other, over=pro + other,
                      under=n - exact - pro - other)
        for key, count in counts.items():
            check(rate[key + '_n'] == count and rate[key + '_rate'] == count / n, key)
        parts.append(cells)
    total = parts[0]
    check((total == sum(parts[1:])).all() and list(total.sum(axis=0)) == [219, 234, 12, 10],
          'source rollup')
    return total


def validate(tables, routers):
    def indexed(name, keys, size):
        frame = tables[name + '.csv'].set_index(keys, verify_integrity=True).sort_index()
        check(len(frame) == size and set(frame.index.get_level_values(0)) == set(routers), name)
        return frame

    diag = indexed('routers', 'router', 5)
    bounds = indexed('router_bounds', 'router', 5)
    matrix = indexed('matrix', ['router', 'source', 'choice'], 75)
    rates = indexed('error_rates', ['router', 'source'], 25)
    for router, row in diag.iterrows():
        cells = profile(matrix, rates, router)
        exact = cells.trace()
        skipped = cells[1, 0] + cells[2, :2].sum()
        observed = 475 - skipped
        bound = bounds.loc[router]
        counts = dict(assigned_n=475, observed_correct=exact, observed_n=observed, skipped_n=skipped)
        counts.update(zip(('pred_' + tier for tier in TIERS), cells.sum(axis=1)))
        for key, value in counts.items():
            check(row[key] == bound[key] == value, key)
        check(row.min_tier_n == 465 and row.all_wrong_n == 10 and row.min_tier_matches == exact
              and row.min_tier_agreement == exact / 465 and row.observed_accuracy == exact / observed
              and row.observed_coverage == observed / 475 and row.skipped_rate == skipped / 475
              and row.latency_n == 475, 'diagnostics')
        check(bound.lower_bound == exact / 475 and bound.upper_bound == (exact + skipped) / 475,
              'assigned bounds')
        for field in ('accuracy', 'assigned_accuracy', 'cost_usd', 'apgr', 'cpt'):
            reason = row[field.removesuffix('_usd') + '_reason']
            check(pd.isna(row[field]) and pd.notna(reason) and bool(reason.strip()), field)
        check(pd.isna(row.local_auc) == (router == 'R1_rule'), 'local_auc')

    pairs = tables['pairwise_bounds.csv']
    expected = {frozenset(pair) for pair in combinations(routers, 2)}
    check(len(pairs) == 10 and {frozenset((p.router_a, p.router_b)) for p in pairs.itertuples()}
          == expected, 'unordered pairs')
    for p in pairs.itertuples():
        a, b = diag.loc[p.router_a], diag.loc[p.router_b]
        shared = p.same_tier_skipped_n
        diff = a.observed_correct - b.observed_correct
        low, high = diff - b.skipped_n + shared, diff + a.skipped_n - shared
        check(p.assigned_n == 475 and 0 <= shared <= min(a.skipped_n, b.skipped_n, p.same_tier_n)
              and p.same_tier_n <= 475 and (p.delta_lower_count, p.delta_upper_count) == (low, high)
              and (p.delta_lower_bound, p.delta_upper_bound) == (low / 475, high / 475), 'pair bounds')


def export(output=OUTPUT, audit=ROOT / AUDIT):
    inputs, files, tables, outputs, sources = {}, {}, {}, {}, {}

    def verified(folder, name, expected):
        raw = (audit / folder / name).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != expected:
            raise ValueError(f'SHA-256 mismatch: {folder}/{name}')
        inputs[str(AUDIT / folder / name)] = digest
        return raw

    for folder, (task, pin, names) in SOURCES.items():
        meta = json.loads(verified(folder, 'manifest.json', pin))
        sources[task] = meta
        for name in names:
            raw = verified(folder, name, meta['output_sha256'][name])
            files[name] = raw  # No float formatting, null coercion or reason rewriting.
            frame = pd.read_csv(io.BytesIO(raw), float_precision='round_trip')
            tables[name] = frame
            outputs[name] = dict(task=task, source=str(AUDIT / folder / name), rows=len(frame),
                                 sha256=hashlib.sha256(raw).hexdigest(), columns=list(frame.columns))

    diag, bounds, errors = sources['AP9408'], sources['AP9602'], sources['AP9603']
    validate(tables, diag['routers'])
    manifest = {
        'scope': 'Val only, R1–R3 fixed diagnostic threshold; not optimized, not R1–R7 or official KPIs.',
        'inputs_sha256': inputs, 'outputs': outputs, 'null_literal': 'null',
        **{key: errors[key] for key in ('mode', 'seed', 'routers', 'diagnostic_threshold', 'r3_head',
            'selection_or_lock', 'val_assigned', 'val_solvable', 'val_all_wrong', 'val_excluded',
            'excluded_status', 'test_evaluated', 'test_excluded_context')},
        'test_excluded_plan_only': 29, 'val_n': 493, 'unordered_pairs': bounds['unordered_pairs'],
        'latency': diag['latency'], 'r3_vectors': diag['r3_vectors'], 'diagnostics': diag['interpretation'],
        'accuracy': 'Full val accuracy and assigned point accuracy unknown; observed_accuracy = '
                    'observed_correct / observed_n only. Skipped outcomes are not failures.',
        'bounds': bounds['bounds'], 'delta': bounds['delta'],
        'errors': errors['interpretation'] + ' Do not sum TOTAL with source rows.',
        'review': 'AP9605 WARN: original inputs and cached embeddings not independently verified.',
    }
    files['manifest.json'] = (json.dumps(manifest, indent=2, allow_nan=False) + '\n').encode()
    output.mkdir(parents=True, exist_ok=True)
    for path in output.iterdir():
        if path.is_symlink() or path.name not in files or path.read_bytes() != files[path.name]:
            raise FileExistsError(path)
    for name, raw in files.items():
        if not (output / name).exists():
            with (output / name).open('xb') as stream:
                stream.write(raw)
    return manifest


if __name__ == '__main__':
    export()
