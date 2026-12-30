"""Build the pinned week-5 validation packet offline; never dispatch chains."""
import json
import sys
from hashlib import sha256
from pathlib import Path

import pandas as pd

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import cascade_val_panel as panel
from scripts.run_chains import select_hard_questions

OUTPUT = panel.EXPORT.parent.parent / 'chain-hard-val'
PACKET = 'questions.jsonl'
DATASET_SHA256 = '4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128'
# Independently derived from AP9401 assigned.label.isin([2, 3]), sorted (id, label).
MEMBERS_SHA256 = '352f50226cc519d177082f9b6e3c93deef94b454c7f8a500cbace8e8001b4cec'


def _select(assigned: pd.DataFrame, excluded: pd.DataFrame) -> pd.DataFrame:
    val = pd.concat([assigned, excluded], ignore_index=True)
    if val.id.duplicated().any():
        raise ValueError('Duplicate validation ID')
    if not val.split.eq('val').fillna(False).all():
        raise ValueError('Invalid split')
    if (not assigned.status.eq('assigned').fillna(False).all()
            or not excluded.status.isin(['unknown_review', 'incomplete']).all()
            or not excluded.label.isna().all()):
        raise ValueError('Invalid cascade status')

    # Allowlist before selection: never pass response metadata to the runner.
    rows = assigned.loc[:, [*panel.FIELDS, 'label']].to_dict('records')
    for row in rows:
        if type(row['label']) is not int or row['label'] not in range(4):
            raise ValueError('Invalid assigned label')
        if any(not isinstance(row[k], str) or not row[k].strip() for k in panel.FIELDS):
            raise ValueError('Invalid text field')
    selected = select_hard_questions(rows, split_name='val')
    pairs = sorted((r['id'], r['label']) for r in selected)
    if sha256(json.dumps(pairs, ensure_ascii=False).encode()).hexdigest() != MEMBERS_SHA256:
        raise ValueError('Hard validation membership mismatch')
    return pd.DataFrame(selected).sort_values('id').assign(review_status='not_reviewed')


def _json_line(row: dict) -> bytes:
    return (json.dumps(row, ensure_ascii=False, sort_keys=True, allow_nan=False) + '\n').encode()


def prepare(output: Path = OUTPUT) -> dict:
    assigned, excluded = panel.load_cascade_val_panel()
    dataset_hash = sha256(panel.DATASET.read_bytes()).hexdigest()
    if dataset_hash != DATASET_SHA256:
        raise ValueError('Dataset SHA-256 mismatch')
    hard = _select(assigned, excluded)
    payload = b''.join(_json_line(row) for row in hard.to_dict('records'))
    manifest = {
        'split': 'val', 'review_status': 'not_reviewed',
        'input_sha256': {'dataset.jsonl': dataset_hash, 'plan.json': panel.PLAN_SHA256,
                         panel.EXPORT.name: panel.EXPORT_SHA256},
        'output_sha256': {PACKET: sha256(payload).hexdigest()},
        'assigned': len(assigned), 'excluded': len(excluded),
        'excluded_by_status': excluded.status.value_counts().to_dict(),
        'assigned_not_hard': len(assigned) - len(hard),
        'ids': hard.id.nunique(), 'groups': hard.group_id.nunique(),
        'by_label': hard.label.astype(str).value_counts().to_dict(),
        'by_source': hard.source.value_counts().to_dict(),
        'by_source_label': pd.crosstab(hard.source, hard.label.astype(str)).to_dict('index'),
    }
    files = {PACKET: payload, 'manifest.json': _json_line(manifest)}
    output.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        path = output / name
        if path.exists() and path.read_bytes() != content:
            raise ValueError(f'Existing {name} SHA-256 mismatch; refusing overwrite')
    for name, content in files.items():
        if not (output / name).exists():
            with (output / name).open('xb') as stream:
                stream.write(content)
    return manifest


if __name__ == '__main__':
    print(json.dumps(prepare(), sort_keys=True))
