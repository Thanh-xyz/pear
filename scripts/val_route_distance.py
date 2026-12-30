"""Ordinal routing distances from the frozen AP9603 validation profile only."""
import hashlib
import io
import json
import math
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'data/processed/audits/2026-12-26'
PROFILE = BASE / 'val-router-error-profile'
OUTPUT = BASE / 'val-route-distance'
PIN = 'f2319798433115bb8b481b2ff168193d4b428ee49efd19bd65073c2f43d156ed'
SOURCES = ('math_vi', 'vigsm8k', 'vimathqa', 'vnhsge')
BINS = ('local_instead_of_pro', 'under_one', 'exact', 'over_one', 'pro_instead_of_local')


def summarize(details, matrix, rates, routers, sources=SOURCES):
    data = details.copy()
    if data.duplicated(['router', 'id']).any() or data.id.eq('').any():
        raise ValueError('Duplicate or empty id within router')
    if set(data.router) != set(routers) or not data.source.isin(sources).all():
        raise ValueError('Unexpected router or source')
    if not data.choice.isin(['0', '1', '2']).all() or not data.label.isin(['0', '1', '2', '3']).all():
        raise ValueError('Invalid choice or label')
    panel = data[['id', 'source', 'label']].drop_duplicates()
    if panel.id.duplicated().any() or len(data) != len(panel) * len(routers):
        raise ValueError('Inconsistent validation panel')
    data['choice'] = data.choice.astype(int)
    data['label'] = data.label.astype(int)
    scopes = [(r, s) for r in routers for s in ('TOTAL', *sources)]
    ref = rates.set_index(['router', 'source'], verify_integrity=True)
    cells = matrix.set_index(['router', 'source', 'choice'], verify_integrity=True)
    if set(ref.index) != set(scopes) or set(cells.index) != {
        (r, s, str(i)) for r, s in scopes for i in range(3)
    }:
        raise ValueError('Incomplete reference keys')

    rows = []
    for router, source in scopes:
        part = data[data.router == router]
        if source != 'TOTAL':
            part = part[part.source == source]
        counts = part.groupby(['choice', 'label']).size()
        for choice in range(3):
            row = cells.loc[(router, source, str(choice))]
            for label in range(4):
                if int(row[f'label_{label}']) != counts.get((choice, label), 0):
                    raise ValueError(f'Matrix mismatch: {router}/{source}/{choice}/{label}')

        solved = part[part.label != 3]
        n = len(solved)
        bins = (solved.choice - solved.label).value_counts().reindex(range(-2, 3), fill_value=0).tolist()
        record = dict(router=router, source=source, assigned_n=len(part), all_wrong_n=len(part)-n,
                      solvable_denominator=n)
        expected = ref.loc[(router, source)]
        if sum(bins) != n or any(int(expected[k]) != record[k] for k in list(record)[2:]):
            raise ValueError(f'Denominator mismatch: {router}/{source}')
        for key, count in [('under', sum(bins[:2])), ('exact', bins[2]), ('over', sum(bins[3:]))]:
            rate = expected[key + '_rate']
            valid = math.isclose(float(rate), count/n, rel_tol=1e-12) if n else pd.isna(rate) or rate in ('', 'null')
            if int(expected[key + '_n']) != count or not valid:
                raise ValueError(f'Error rates mismatch: {router}/{source}/{key}')
        for key, count in zip(BINS, bins):
            record[key + '_n'] = count
            record[key + '_rate'] = count/n if n else None
        rows.append(record)
    return pd.DataFrame(rows)


def run(output=OUTPUT):
    raw = (PROFILE / 'manifest.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError('Profile manifest changed')
    profile = json.loads(raw)
    inputs = {'manifest.json': PIN}
    frames = []
    for name in ('by_id.csv', 'matrix.csv', 'error_rates.csv'):
        raw = (PROFILE / name).read_bytes()
        inputs[name] = hashlib.sha256(raw).hexdigest()
        if inputs[name] != profile['output_sha256'][name]:
            raise ValueError(f'Profile changed: {name}')
        frames.append(pd.read_csv(io.BytesIO(raw), dtype=str, keep_default_na=False))
    result = summarize(*frames, profile['routers'])
    output.mkdir(parents=True, exist_ok=False)
    csv = output / 'distance.csv'
    result.to_csv(csv, index=False, na_rep='null')
    manifest = dict(
        split='val', test_evaluated=0, profile=str(PROFILE.relative_to(ROOT)), input_sha256=inputs,
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        output_sha256={csv.name: hashlib.sha256(csv.read_bytes()).hexdigest()}, rows=len(result),
        tiers=profile['tiers_in_order'], choice_minus_label=dict(zip(BINS, range(-2, 3))),
        val_excluded=profile['val_excluded'], cost_usd=None, latency=None, accuracy_loss=None,
        interpretation='Ordinal only. Rates divide by labels 0-2, null when empty. Label 3 has no '
                       'minimum tier. Exact means tier match, not accuracy. No USD, latency or accuracy loss inferred.',
    )
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    run()
