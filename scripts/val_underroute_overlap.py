"""Compare under-route ID sets on the frozen AP9603 validation panel only."""

import argparse
import hashlib
import json
from io import BytesIO
from itertools import combinations
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'data/processed/audits/2026-12-26/val-router-error-profile'
OUTPUT = PROFILE.parent / 'val-underroute-overlap'
PROFILE_SHA = 'f2319798433115bb8b481b2ff168193d4b428ee49efd19bd65073c2f43d156ed'
ROUTERS = ('R1_rule', 'R1_tree', 'R2_tfidf_binary', 'R2_tfidf_multiclass', 'R3_embed')
SOURCES = ('math_vi', 'vigsm8k', 'vimathqa', 'vnhsge')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def load_profile(directory):
    raw = (directory / 'manifest.json').read_bytes()
    if digest(raw) != PROFILE_SHA:
        raise ValueError('Unexpected profile manifest SHA-256')
    ref = json.loads(raw)
    hashes = {'manifest.json': digest(raw)}

    def read_table(name):
        data = (directory / name).read_bytes()
        hashes[name] = digest(data)
        if hashes[name] != ref['output_sha256'][name]:
            raise ValueError(f'Unexpected {name} SHA-256')
        return pd.read_csv(BytesIO(data), dtype=str, keep_default_na=False)

    details = read_table('by_id.csv')
    rates = read_table('error_rates.csv')
    return details, rates, ref, hashes


def panel(details):
    """One row per assigned ID, including label 3 for exclusion accounting."""
    metadata = ['source', 'group_id', 'label']
    for column in ['id', 'router', 'choice', 'error_type', *metadata]:
        if details[column].isna().any() or details[column].astype(str).str.strip().eq('').any():
            raise ValueError(f'Missing {column}')
    if details.duplicated(['id', 'router']).any():
        raise ValueError('Duplicate ID-router')
    groups = details.groupby('id')
    if set(details.router) != set(ROUTERS) or not groups.size().eq(len(ROUTERS)).all():
        raise ValueError('Expected all five routers on every ID')
    if groups[metadata].nunique().ne(1).any().any():
        raise ValueError('Inconsistent ID metadata')
    if not details.source.isin(SOURCES).all():
        raise ValueError('Unexpected source')
    labels, choices = details.label.astype(str), details.choice.astype(str)
    if not labels.isin(list('0123')).all() or not choices.isin(list('012')).all():
        raise ValueError('Invalid label or choice')
    under = labels.ne('3') & choices.astype(int).lt(labels.astype(int))
    if not (under.eq(details.error_type.eq('under')).all() and
            labels.eq('3').eq(details.error_type.eq('all_wrong')).all()):
        raise ValueError('Inconsistent error_type')
    flags = details.assign(under=under).pivot(index='id', columns='router', values='under')
    ids = groups[metadata].first().join(flags[list(ROUTERS)].astype(int))
    ids['under_count'] = ids[list(ROUTERS)].sum(axis=1)
    return ids.reset_index()


def aggregate(details):
    ids = panel(details)
    eligible = ids[ids.label.astype(str) != '3']
    pairs, histogram, margins = [], [], []
    for source in ('TOTAL', *SOURCES):
        assigned = len(ids) if source == 'TOTAL' else int(ids.source.eq(source).sum())
        block = eligible if source == 'TOTAL' else eligible[eligible.source == source]
        scope = dict(source=source, assigned_n=assigned, all_wrong_n=assigned - len(block),
                     solvable_denominator=len(block))
        for k in range(len(ROUTERS) + 1):
            histogram.append(dict(**scope, under_count=k, id_n=int(block.under_count.eq(k).sum())))
        sets = {r: set(block.loc[block[r].eq(1), 'id']) for r in ROUTERS}
        unique = set(block.loc[block.under_count.eq(1), 'id'])
        common = len(set.intersection(*sets.values()))
        for router, errors in sets.items():
            margins.append(dict(**scope, router=router, under_n=len(errors),
                                exclusive_n=len(errors & unique), all_five_n=common))
        for a, b in combinations(ROUTERS, 2):
            left, right = sets[a], sets[b]
            intersection, union = len(left & right), len(left | right)
            pairs.append(dict(**scope, router_a=a, router_b=b, intersection_n=intersection,
                              union_n=union, only_a_n=len(left - right), only_b_n=len(right - left),
                              jaccard=intersection / union if union else None))
    return {'by_id.csv': eligible, 'pairs.csv': pd.DataFrame(pairs),
            'histogram.csv': pd.DataFrame(histogram), 'margins.csv': pd.DataFrame(margins)}


def run(output=OUTPUT):
    details, rates, ref, hashes = load_profile(PROFILE)
    tables = aggregate(details)
    margins = tables['margins.csv']
    keys = ['source', 'router']
    fields = ['assigned_n', 'all_wrong_n', 'solvable_denominator', 'under_n']
    actual = margins.set_index(keys)[fields].sort_index()
    expected = rates.set_index(keys)[fields].astype(int).sort_index()
    if not actual.equals(expected):
        raise ValueError('Margins differ from error_rates.csv')
    if (actual.loc[('TOTAL', 'R1_tree')].tolist() != [475, 10, 465, 129] or
            actual.loc[('TOTAL', 'R3_embed'), 'under_n'] != 115):
        raise ValueError('Unexpected frozen val totals')

    output.mkdir(parents=True, exist_ok=False)
    outputs = {}
    for name, table in tables.items():
        path = output / name
        table.to_csv(path, index=False, na_rep='null')
        outputs[name] = digest(path.read_bytes())
    inputs = {str((PROFILE / name).relative_to(ROOT)): sha for name, sha in hashes.items()}
    inputs['scripts/val_underroute_overlap.py'] = digest(Path(__file__).read_bytes())
    manifest = {
        'mode': 'offline_val_diagnostic_only', 'test_evaluated': 0, 'selection_or_lock': False,
        'routers': ROUTERS, 'sources': SOURCES, 'input_rows': len(details),
        'val_assigned': ref['val_assigned'], 'val_solvable': len(tables['by_id.csv']),
        'val_all_wrong': ref['val_all_wrong'], 'val_excluded_upstream': ref['val_excluded'],
        'matched_error_rates_rows': len(actual),
        'definitions': [
            'Unit: distinct val ID, not group or router row. Use labels 0-2 only per source or TOTAL; '
            'label 3 has no minimum tier and is excluded even from histogram bin 0.',
            'by_id flags: choice < label (local=0, flash=1, pro=2). under_count sums the five flags.',
            'only_a/b compare two routers only. Jaccard = intersection_n / union_n; null if empty.',
            'exclusive_n: only this router among five. all_five_n repeats the same intersection '
            'for each router in scope. Union of five = solvable_denominator minus histogram bin 0.',
        ],
        'limits': 'ID overlap is not answer accuracy. No skipped outcomes inferred, model replay, '
                  'test access, tuning, manual review or generalization beyond this val panel.',
        'input_sha256': inputs, 'output_sha256': outputs,
    }
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return margins


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(run().to_string(index=False))
