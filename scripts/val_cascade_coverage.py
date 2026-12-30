"""Descriptive val-only tables for the pinned AP9401 panel (no router metrics)."""
import json
from hashlib import sha256
from pathlib import Path

import pandas as pd

if __package__:
    from . import cascade_val_panel as panel
else:
    import cascade_val_panel as panel


OUTPUT = panel.EXPORT.parent.parent / 'val-cascade-coverage'
ROOT = panel.DATA.parent


def summarize(assigned, excluded):
    if (not assigned.status.isin(['assigned']).all() or not assigned.label.isin(range(4)).all()
            or not excluded.status.isin(['unknown_review', 'incomplete']).all()
            or excluded.label.notna().any()):
        raise ValueError('Invalid status or label for partition')
    rows = pd.concat([assigned, excluded], ignore_index=True)
    if not rows.split.isin(['val']).all():
        raise ValueError('Expected val only')
    for key in ('id', 'group_id', 'source'):
        if not rows[key].map(lambda x: isinstance(x, str) and bool(x.strip())).all():
            raise ValueError(f'Missing or invalid {key}')
    if rows.id.duplicated().any():
        raise ValueError('Duplicate id')

    coverage, distribution = [], []
    for source, block in [*rows.groupby('source', observed=True), ('TOTAL', rows)]:
        labeled = block.loc[block.status == 'assigned']
        n = len(labeled)
        counts = block.status.value_counts()
        stats = dict(source=source, ids=len(block), groups=block.group_id.nunique(),
                     assigned=n, unknown_review=counts.get('unknown_review', 0),
                     incomplete=counts.get('incomplete', 0),
                     coverage=n / len(block) if len(block) else None)
        for tier in panel.TIERS:
            slots = labeled.slot_status.map(lambda s: s[tier])
            if not slots.isin(['complete', 'skipped_cascade']).all():
                raise ValueError(f'Unexpected assigned slot for {tier}')
            stats[f'{tier}_observed'] = (slots == 'complete').sum()
            stats[f'{tier}_skipped'] = (slots == 'skipped_cascade').sum()
        coverage.append(stats)
        for label in range(4):
            count = (labeled.label == label).sum()
            distribution.append(dict(source=source, label=label, count=count,
                                     assigned_denominator=n, share=count / n if n else None))
    return pd.DataFrame(coverage), pd.DataFrame(distribution)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def export(out_dir=OUTPUT):
    coverage, distribution = summarize(*panel.load_cascade_val_panel())
    inputs = [panel.DATASET, panel.EXPORT, panel.EXPORT.with_suffix('.jsonl.sha256'),
              panel.PLAN, Path(panel.__file__).resolve(), Path(__file__).resolve()]
    manifest = {
        'split': 'val',
        'inputs_sha256': {str(p.relative_to(ROOT)): digest(p) for p in inputs},
        'outputs_sha256': {},
        'global_groups': int(coverage.groups.iloc[-1]),
        'sum_source_groups': int(coverage.groups.iloc[:-1].sum()),
        'definitions': 'coverage = assigned / ids; share = count / assigned_denominator; '
                       'blank = undefined. TOTAL counts distinct groups across sources. '
                       'Tier counts use assigned only; skipped is unobserved, not incorrect.',
        'limitations': 'Cascade labels with conservative review are not absolute ground truth. '
                       'Coverage differences establish neither causality nor random missingness. '
                       'Assigned label shares need not represent all validation IDs.',
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, table in [('coverage_by_source.csv', coverage), ('label_distribution.csv', distribution)]:
        path = out_dir / name
        table.to_csv(path, index=False, encoding='utf-8')
        manifest['outputs_sha256'][name] = digest(path)
    (out_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    export()
