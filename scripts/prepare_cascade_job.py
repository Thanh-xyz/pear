"""Freeze the dedicated held-out cascade allocation offline, without dispatch."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

# src.config otherwise loads credentials at import time.
with patch('dotenv.load_dotenv', return_value=False):
    from src.collection_ledger import Ledger, initialize
    from src.resumable_collection import (
        TIERS, _collection_labels, _heldout_view, digest, load_dataset,
        validate_contract, verify_job_pins,
    )

RESPONSES = ROOT / 'data/responses'
HELDOUT = RESPONSES / 'resumable-labels-heldout-v1'
JOB = RESPONSES / 'resumable-labels-cascade-v1'
CASCADE_REGISTRY = ROOT / 'data/processed/label-collection-cascade-registry.json'
HELDOUT_HASH = 'fdb820f0d1df9f29a651e4fd86d2603b683a70d42036eb55adb4bc283846805f'


def prepare():
    raw = (HELDOUT / 'plan.json').read_bytes()
    if sha256(raw).hexdigest() != HELDOUT_HASH:
        raise ValueError('Unexpected held-out reference plan')
    reference = json.loads(raw)
    verify_job_pins(reference, HELDOUT)
    pins = reference['input_pins']
    dataset, _, contract_file, manifest = (Path(pin['path']) for pin in pins[:4])
    parent, identity = load_dataset(dataset)
    contract = json.loads(contract_file.read_text())
    validate_contract(contract, identity)
    if parent.groupby('group_id').split.nunique().gt(1).any():
        raise ValueError('Problem groups cross splits')

    data, cp, mp, frame, child = _heldout_view(dataset, identity, contract, manifest, JOB, parent)
    if any(reference[key] != value for key, value in child.items()):
        raise ValueError('Held-out identity changed')
    if frame.split.value_counts().to_dict() != {'val': 493, 'test': 494}:
        raise ValueError('Unexpected held-out split counts')
    labels, summary, _ = _collection_labels(frame, child, mp, reference['contract'], view=True)
    # Reuse the exact pinned order rather than duplicating the group shuffle.
    order = reference['ordered_ids']
    missing = labels.loc[labels.label.isna(), 'id']
    if len(order) != 987 or len(set(order)) != 987 or set(order) != set(missing):
        raise ValueError('Held-out ID coverage changed')
    slots = [dict(id=i, tier=t, slot_key=f'{i}/{t}') for i in order for t in TIERS]
    if len(slots) != 2961 or slots != json.loads((HELDOUT / 'slots.json').read_text()):
        raise ValueError('Held-out slot allocation changed')

    # Rebind only the four view paths. Retain their expected hashes.
    view = [data, data.with_name('manifest.json'), cp, mp]
    inputs = pins[:4] + [dict(pin, path=str(path)) for pin, path in zip(pins[4:8], view, strict=True)] + pins[8:]
    key = sha256(('cascade:' + reference['job_key']).encode()).hexdigest()
    runtime = [dict(pin, sha256=digest(pin['path'])) for pin in reference['runtime_pins']]
    plan = dict(reference, collection_mode='cascade', job_key=key, dataset_path=str(data),
                contract_path=str(cp), base_manifest_path=str(mp), input_pins=inputs,
                runtime_pins=runtime, prior_assigned_rows=summary['assigned_rows'])
    verify_job_pins(plan, JOB)
    initialize(JOB, plan, slots, registry_path=CASCADE_REGISTRY)
    with Ledger(JOB, registry_path=CASCADE_REGISTRY) as ledger:
        verify_job_pins(ledger.plan, JOB)
        return ledger.snapshot()['slot_counts']


if __name__ == '__main__':
    print(prepare())
