"""Offline-first cascade for a dedicated ledger with collection_mode='cascade'.

Run with an injected, ledger-aware transport and a trusted grader. The standard
export preserves raw evidence and leaves incomplete three-tier labels null.
Cascade decisions are returned separately and can be replayed from the ledger.
"""

import json
from hashlib import sha256

from scripts.cascade_transport import CascadeRateLimited
from src.collection_cloud_defer import DEFERRED_STATUS
from src.collection_ledger import Ledger, LedgerBlocked
from src.labeling import TIERS


def next_tier(results: tuple[bool, ...]) -> str | None:
    """Only a validated prefix of wrong answers permits another attempt."""
    if len(results) > len(TIERS) or any(type(value) is not bool for value in results):
        raise ValueError('A missing or ungraded response cannot count as wrong')
    if any(results) or len(results) == len(TIERS):
        return None
    return TIERS[len(results)]


def decide_label(correct_local: bool, correct_flash: bool | None,
                 correct_pro: bool | None) -> int:
    """Allow absent suffixes only after the first correct response."""
    results = (correct_local, correct_flash, correct_pro)
    for index, correct in enumerate(results):
        if type(correct) is not bool:
            raise ValueError('Missing required grade')
        if correct:
            return index
    return 3


def collect_one(ledger: Ledger, identifier: str, chunk_id: str, generate, grade) -> int | None:
    """Run under the Ledger lock. generate(ledger, attempt_id, id, tier) must
    reserve and record HTTP via Ledger and return the actual response dict.
    grade(response) must use the frozen gold and return bool or None.
    """
    if ledger.plan.get('collection_mode') != 'cascade':
        raise LedgerBlocked('dedicated_cascade_job_required')
    stored = {row['tier']: row for row in ledger.responses() if row['id'] == identifier}
    keys = tuple(f'{identifier}/{t}' for t in TIERS)
    if ledger.db.execute("SELECT 1 FROM slots WHERE slot_key IN (?,?,?) "
                         "AND status IN ('unknown_review',?)", (*keys, DEFERRED_STATUS)).fetchone():
        return None
    results = ()
    while (tier := next_tier(results)) is not None:
        row = stored.get(tier)
        if row is None:
            attempt = ledger.begin_attempt(f'{identifier}/{tier}', chunk_id)
            try:
                row = generate(ledger, attempt, identifier, tier)
                ledger.finish_attempt(attempt, 'complete', response=row)
            except CascadeRateLimited:
                # Transport already closed the attempt and persisted the cooldown.
                raise
            except Exception:
                ledger.finish_attempt(attempt, 'uncertain', reason='cascade_error')
                raise
        correct = grade(row)
        # Store the trusted decision separately so raw response hashes survive replay.
        with ledger.db:
            if type(correct) is not bool:
                ledger.db.execute(
                    "UPDATE slots SET status='unknown_review', reason=? "
                    "WHERE slot_key IN (?,?,?) AND (status='pending' OR slot_key=?)",
                    (f'ungraded_{tier}', *keys, f'{identifier}/{tier}'))
                return None
            ledger.db.execute("UPDATE slots SET reason=? WHERE slot_key=? AND status='complete'",
                              (f'correct_{tier}={int(correct)}', f'{identifier}/{tier}'))
        results += (correct,)

    label = decide_label(*(results + (None,) * (len(TIERS) - len(results))))
    with ledger.db:
        for tier in TIERS[len(results):]:
            ledger.db.execute(
                "UPDATE slots SET status='skipped_cascade', reason=? "
                "WHERE slot_key=? AND status='pending'",
                (f'correct_{TIERS[label]}', f'{identifier}/{tier}'),
            )
    return label


def _decision(slots, grades):
    for index, tier in enumerate(TIERS):
        status, reason = slots[tier]
        if status == 'unknown_review':
            return None, status, reason
        if status != 'complete':
            return None, 'incomplete', status
        if type(grades[tier]) is not bool:
            return None, 'unknown_review', f'ungraded_{tier}'
        if grades[tier]:
            if any(slots[t] != ('skipped_cascade', f'correct_{tier}')
                   for t in TIERS[index + 1:]):
                return None, 'incomplete', 'unconfirmed_suffix'
            return index, 'assigned', None
    return 3, 'assigned', None


def export_cascade(job_dir, registry_path):
    """Export a content-addressed snapshot after closing the collection ledger."""
    with Ledger(job_dir, registry_path) as ledger:
        plan = ledger.plan
        if plan.get('collection_mode') != 'cascade':
            raise LedgerBlocked('dedicated_cascade_job_required')
        responses = {(r['id'], r['tier']): r for r in ledger.responses()}
        hashes = dict(ledger.db.execute(
            "SELECT slot_key,response_sha256 FROM attempts WHERE state='complete'"))
        meta = dict(ledger.db.execute('SELECT key,value FROM meta'))
        provenance = dict(job_key=plan['job_key'], dataset_sha256=plan['dataset_sha256'],
                          plan_sha256=meta['plan_sha256'], slots_sha256=meta['slots_sha256'])
        groups = {}
        for payload, status, reason in ledger.db.execute(
                'SELECT payload,status,reason FROM slots ORDER BY position'):
            slot = json.loads(payload)
            groups.setdefault(slot['id'], {})[slot['tier']] = (status, reason)

        lines = []
        for identifier, slots in groups.items():
            if set(slots) != set(TIERS):
                raise LedgerBlocked('cascade_slot_mismatch')
            grades, evidence = {}, {}
            for tier, (status, reason) in slots.items():
                row = responses.get((identifier, tier))
                grades[tier] = None
                if row is not None:
                    evidence[tier] = hashes[f'{identifier}/{tier}']
                if status == 'complete' and row is not None:
                    key = f'correct_{tier}'
                    if reason in (f'{key}=0', f'{key}=1'):
                        grades[tier] = reason == f'{key}=1'
                    elif type(row.get(key)) is bool:
                        grades[tier] = row[key]
            label, state, reason = _decision(slots, grades)
            record = dict(id=identifier, label=label, status=state, reason=reason,
                          slot_status={t: slots[t][0] for t in TIERS},
                          skipped=[t for t in TIERS if slots[t][0] == 'skipped_cascade'],
                          provenance=provenance, response_sha256=evidence,
                          **{f'correct_{t}': grades[t] for t in TIERS})
            lines.append(json.dumps(record, sort_keys=True) + '\n')
        body = ''.join(lines).encode()
        digest = sha256(body).hexdigest()
        directory = ledger.job_dir / 'exports' / 'cascade' / digest
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / 'labels-cascade.jsonl'
        if path.exists():
            if path.read_bytes() != body:
                raise LedgerBlocked('cascade_export_hash_drift')
        else:
            with path.open('xb') as stream:
                stream.write(body)
        return dict(path=str(path), sha256=digest, rows=len(lines))


def export_evidence(job_dir):
    """Call after closing the ledger. Delay config loading until explicit export."""
    from src.resumable_collection import export_collection

    return export_collection(job_dir)
