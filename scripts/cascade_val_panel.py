"""Read-only validation panel for the 2026-12-26 cascade snapshot, not a test gate.

Only the assigned subset is suitable for label-based diagnostics. Never treat
skipped tiers as observed outcomes or this panel as complete held-out coverage.
"""

from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

import pandas as pd


DATA = Path(__file__).resolve().parents[1] / 'data'
EXPORT = DATA / 'processed/audits/2026-12-26/cascade-export/labels-cascade.jsonl'
DATASET = DATA / 'processed/versions/150506-226498-data-registry-v2/dataset.jsonl'
PLAN = DATA / 'responses/resumable-labels-cascade-v1/plan.json'
EXPORT_SHA256 = 'ff4caeb4b9ee207c125825fa6f649193a32991714fc1623bd3614581ec04d75d'
PLAN_SHA256 = 'e931c333aac239f5235a46439680da49d197c53889de4588a78fb7cff5128eb8'
TIERS = ('local', 'flash', 'pro')
FIELDS = ('id', 'group_id', 'split', 'source', 'question', 'gold')
LABEL_FIELDS = ('status', 'label', 'reason', 'skipped', 'slot_status', 'provenance',
                'response_sha256', 'correct_local', 'correct_flash', 'correct_pro')


def _canonical_hash(obj) -> str:
    # Ledger identities are hashes of canonical JSON, not the plan file bytes.
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                             separators=(',', ':')).encode()).hexdigest()


def _heldout_rows(raw: bytes, plan: dict) -> dict[str, dict]:
    pins = plan['input_pins']
    if plan['collection_mode'] != 'cascade' or plan['splits'] != ['val', 'test']:
        raise ValueError('Expected a held-out cascade plan')
    if not sha256(raw).hexdigest() == plan['parent_dataset_sha256'] == pins[0]['sha256']:
        raise ValueError('Parent dataset SHA-256 mismatch')

    ids = set()
    groups = {}
    heldout = {}
    view_hash = sha256()
    for line in raw.splitlines(keepends=True):
        row = json.loads(line)
        if any(not isinstance(row.get(k), str) or not row[k].strip() for k in FIELDS):
            raise ValueError('Expected non-empty string dataset fields')
        identifier, split = row['id'], row['split']
        if identifier in ids:
            raise ValueError('Duplicate dataset id')
        ids.add(identifier)
        if split not in ('train', 'val', 'test'):
            raise ValueError('Unexpected dataset split')
        if groups.setdefault(row['group_id'], split) != split:
            raise ValueError('Problem group crosses splits')
        if split != 'train':
            # Reconstruct _heldout_view byte-for-byte; never follow job paths
            # or create a second view, manifest, or ledger.
            view_hash.update(line)
            heldout[identifier] = row

    if set(groups.values()) != {'train', 'val', 'test'}:
        raise ValueError('Expected a proper held-out subset')
    if not (view_hash.hexdigest() == plan['dataset_sha256'] == pins[4]['sha256']
            == plan['contract']['dataset_sha256']):
        raise ValueError('Held-out view SHA-256 mismatch')
    order = plan['ordered_ids']
    if len(order) != len(heldout) or set(order) != set(heldout):
        raise ValueError('Plan ID coverage mismatch')
    return heldout


def _validate_val_label(row: dict) -> None:
    if not set(LABEL_FIELDS).issubset(row):
        raise ValueError('Missing cascade fields')
    status, label = row['status'], row['label']
    slots = row['slot_status']
    if not isinstance(slots, dict) or set(slots) != set(TIERS):
        raise ValueError('Invalid slot_status')
    skipped = [t for t in TIERS if slots[t] == 'skipped_cascade']
    if row['skipped'] != skipped or any(row[f'correct_{t}'] is not None for t in skipped):
        raise ValueError('Inconsistent skipped tiers')
    if status in ('unknown_review', 'incomplete'):
        if label is not None:
            raise ValueError('Excluded row has a label')
        return
    if status != 'assigned' or type(label) is not int or label not in range(4):
        raise ValueError('Invalid assigned label or status')
    for i, tier in enumerate(TIERS):
        expected_slot = 'complete' if i <= label else 'skipped_cascade'
        expected_correct = (i == label) if i <= label else None
        if slots[tier] != expected_slot or row[f'correct_{tier}'] is not expected_correct:
            raise ValueError('Inconsistent assigned cascade outcome')


def _build_val_panel(export: bytes, parent: bytes, plan: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    heldout = _heldout_rows(parent, plan)
    slots = [dict(id=i, tier=t, slot_key=f'{i}/{t}') for i in plan['ordered_ids'] for t in TIERS]
    provenance = dict(dataset_sha256=plan['dataset_sha256'], job_key=plan['job_key'],
                      plan_sha256=_canonical_hash(plan), slots_sha256=_canonical_hash(slots))
    seen = set()
    assigned, excluded = [], []
    for line in export.splitlines():
        record = json.loads(line)
        identifier = record.get('id')
        if not isinstance(identifier, str) or identifier not in heldout:
            raise ValueError('Export id outside held-out view')
        if identifier in seen:
            raise ValueError('Duplicate export id')
        seen.add(identifier)
        if record.get('provenance') != provenance:
            raise ValueError('Cascade provenance mismatch')
        row = heldout[identifier]
        for key in ('split', 'group_id', 'source'):
            if key in record and record[key] != row[key]:
                raise ValueError(f'Export {key} mismatch')
        # Test participates in identity/coverage checks only, never in an
        # analysis frame, a label check, or a metric.
        if row['split'] != 'val':
            continue
        _validate_val_label(record)
        joined = {k: row[k] for k in FIELDS}
        joined.update({k: record[k] for k in LABEL_FIELDS})
        (assigned if record['status'] == 'assigned' else excluded).append(joined)
    if seen != heldout.keys():
        raise ValueError('Incomplete export ID coverage')

    columns = FIELDS + LABEL_FIELDS
    return (pd.DataFrame(assigned, columns=columns), pd.DataFrame(excluded, columns=columns))


def load_cascade_val_panel(export_path: Path = EXPORT, dataset_path: Path = DATASET,
                           plan_path: Path = PLAN) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (assigned_val, excluded_val) from pinned files, including reasons and evidence."""
    export_path = Path(export_path)
    export = export_path.read_bytes()
    if sha256(export).hexdigest() != EXPORT_SHA256:
        raise ValueError('Cascade export SHA-256 mismatch')
    sidecar = export_path.with_name(export_path.name + '.sha256').read_text(encoding='utf-8')
    if sidecar.split() != [EXPORT_SHA256, EXPORT.name]:
        raise ValueError('Cascade export sidecar mismatch')
    raw_plan = Path(plan_path).read_bytes()
    if sha256(raw_plan).hexdigest() != PLAN_SHA256:
        raise ValueError('Cascade plan SHA-256 mismatch')
    assigned, excluded = _build_val_panel(export, Path(dataset_path).read_bytes(), json.loads(raw_plan))
    if (len(assigned) != 475 or len(excluded) != 18
            or assigned.label.value_counts().to_dict() != {0: 219, 1: 234, 2: 12, 3: 10}
            or excluded.status.value_counts().to_dict() != {'unknown_review': 17, 'incomplete': 1}):
        raise ValueError('Unexpected validation coverage for pinned export')
    return assigned, excluded
