"""Package the frozen AP9501/AP9502 aggregates; never load individual examples."""

import hashlib
import io
import json
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[1]
AUDIT = Path('data/processed/audits/2026-12-26')
OUTPUT = ROOT / 'report/results/val-baseline-20261226'
COVERAGE = 'val-cascade-coverage'
BOUNDS = 'val-baseline-bounds'
PINS = {
    COVERAGE: 'd3ab23f507b99f359d34fb4240739dcfb969b3e4a5d240c76188e37992d939d7',
    BOUNDS: 'f02fb8f00a18269fb2274840c9db8925a7aacb00cde387824dc30d0fb008e206',
}


def validate(coverage, labels, bounds):
    by_source = coverage.set_index('source', verify_integrity=True)
    total = by_source.loc['TOTAL']
    sources = by_source.drop('TOTAL')
    counts = ['ids', 'assigned', 'unknown_review', 'incomplete']
    if (total[counts].tolist() != [493, 475, 17, 1]
            or not sources[counts].sum().eq(total[counts]).all()
            or not by_source[counts[1:]].sum(axis=1).eq(by_source.ids).all()):
        raise ValueError('Invalid val coverage denominator')

    distribution = labels.pivot(index='source', columns='label', values='count')
    if (not labels.assigned_denominator.eq(labels.source.map(by_source.assigned)).all()
            or not distribution.sum(axis=1).equals(by_source.assigned.sort_index())
            or distribution.loc['TOTAL'].tolist() != [219, 234, 12, 10]
            or not distribution.drop('TOTAL').sum().eq(distribution.loc['TOTAL']).all()):
        raise ValueError('Invalid label denominator or totals')

    if bounds.baseline.tolist() != ['B0', 'B1', 'B2']:
        raise ValueError('Expected B0–B2')
    for row, tier, observed, correct in zip(bounds.itertuples(), ('local', 'flash', 'pro'),
                                            (475, 256, 22), (219, 234, 12)):
        if ((row.tier, row.panel_n, row.observed_n, row.observed_correct)
                != (tier, 475, observed, correct)
                or row.observed_wrong != observed - correct or row.unobserved != 475 - observed
                or total[tier + '_observed'] != observed
                or sources[tier + '_observed'].sum() != observed):
            raise ValueError('Invalid baseline denominator or counts')


def export(output=OUTPUT, audit=ROOT / AUDIT):
    inputs = {}

    def verified(folder, name, expected):
        raw = (audit / folder / name).read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != expected:
            raise ValueError(f'SHA-256 mismatch: {folder}/{name}')
        inputs[str(AUDIT / folder / name)] = digest
        return raw

    cov, base = (json.loads(verified(folder, 'manifest.json', PINS[folder]))
                 for folder in (COVERAGE, BOUNDS))
    tables = {}
    for name in ('coverage_by_source.csv', 'label_distribution.csv', 'baseline_bounds.csv'):
        if name == 'baseline_bounds.csv':
            raw = verified(BOUNDS, name, base[name + '_sha256'])
        else:
            raw = verified(COVERAGE, name, cov['outputs_sha256'][name])
        tables[name] = pd.read_csv(io.BytesIO(raw), float_precision='round_trip')
    validate(*tables.values())

    manifest = {
        'scope': 'val-only; aggregate offline diagnostics, not an official benchmark',
        'val_n': base['assigned_val'] + base['excluded_val'], 'assigned_val': base['assigned_val'],
        'excluded_val': base['excluded_val'], 'excluded_by_status': base['excluded_by_status'],
        'inputs_sha256': inputs, 'outputs': {}, 'null_literal': 'null',
        'definitions': cov['definitions'] + ' Never sum TOTAL with source rows.',
        'limitations': cov['limitations'],
        **{k: base[k] for k in ('observed_accuracy', 'panel_accuracy', 'bounds', 'unavailable')},
    }
    files = {}
    for name, frame in tables.items():
        frame['split'] = 'val'
        frame['excluded_val'] = base['excluded_val']
        raw = frame.to_csv(index=False, na_rep='null', lineterminator='\n').encode()
        files[name] = raw
        schema = {col: {'i': 'integer', 'f': 'number'}.get(dtype.kind, 'string')
                  for col, dtype in frame.dtypes.items()}
        manifest['outputs'][name] = {
            'sha256': hashlib.sha256(raw).hexdigest(), 'rows': len(frame), 'schema': schema,
        }
    files['manifest.json'] = (json.dumps(manifest, indent=2, allow_nan=False) + '\n').encode()
    output.mkdir(parents=True, exist_ok=True)
    for name, raw in files.items():
        path = output / name
        if path.exists() and path.read_bytes() != raw:
            raise FileExistsError(path)
    for name, raw in files.items():
        path = output / name
        if not path.exists():
            with path.open('xb') as stream:
                stream.write(raw)
    return manifest


if __name__ == '__main__':
    export()
