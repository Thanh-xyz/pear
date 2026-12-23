"""Offline replay on the stopped heldout ledger. Counts completed generations only."""
import json
import sqlite3
import sys
from collections import Counter, defaultdict
from contextlib import closing
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.collect_cascade import TIERS, decide_label, next_tier
from src.answer_extract import grade

JOB = ROOT / 'data/responses/resumable-labels-heldout-v1'
OUT = ROOT / 'data/processed/audits/2026-12-15/152326-517661-worker-brief/workers/T21/replay.json'


def replay(grades):
    prefix = ()
    while (tier := next_tier(prefix)) is not None:
        value = grades[tier]
        if value is None:
            return None, len(prefix) + 1, 'prefix-unknown'
        prefix += (value,)
    label = decide_label(*(prefix + (None,) * (len(TIERS) - len(prefix))))
    return label, len(prefix), 'suffix-unknown' if None in grades.values() else 'assigned'


def load_raw(db, labels):
    results = defaultdict(dict)
    query = '''SELECT s.payload, a.response, a.response_sha256, a.tier
               FROM slots s JOIN attempts a USING(slot_key)
               WHERE s.status='complete' AND a.state='complete' ORDER BY s.position'''
    for payload, raw, digest, tier in db.execute(query):
        slot = json.loads(payload)
        identifier = slot['id']
        item = labels[identifier]
        row = json.loads(raw)
        if (sha256(raw.encode()).hexdigest() != digest or tier not in TIERS
                or slot['tier'] != tier or row['tier'] != tier or tier in results[identifier]
                or any(row[k] != item[k] for k in ('id', 'gold', 'answer_type', 'question_content_sha256'))):
            raise ValueError(f'Invalid ledger binding: {identifier}/{tier}')
        _, correct = grade(row['text'], item['gold'], item['answer_type'])
        results[identifier][tier] = correct
    return results


def savings(total, used):
    return dict(three_tier=total, cascade=used, saved=total-used, saved_fraction=(total-used)/total)


def main():
    snapshot = max((JOB / 'snapshots').glob('*/snapshot.json'), key=lambda p: p.stat().st_mtime_ns)
    meta = json.loads(snapshot.read_bytes())
    data = snapshot.with_name('labels.jsonl').read_bytes()
    if sha256(data).hexdigest() != meta['label_sha256']:
        raise ValueError('Snapshot checksum mismatch')
    labels = {}
    for item in map(json.loads, data.splitlines()):
        if item['id'] in labels or not isinstance(item['id'], str) or not isinstance(item['gold'], str):
            raise ValueError('Invalid snapshot ID or gold')
        labels[item['id']] = item

    ledger = JOB / 'ledger.sqlite'
    if ledger.with_suffix('.sqlite-wal').exists():
        raise ValueError('Requires a stopped, checkpointed ledger')
    with closing(sqlite3.connect(ledger.as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        results = load_raw(db, labels)
        slots = db.execute("SELECT count(*) FROM slots WHERE status='complete'").fetchone()[0]
    if slots != sum(map(len, results.values())) or slots != meta['collected_new_responses']:
        raise ValueError('Ledger and snapshot coverage differ')

    rows, mismatches, grade_diffs = [], [], []
    groups = Counter({'assigned': 0, 'prefix-unknown': 0, 'suffix-unknown': 0})
    for identifier, grades in results.items():
        if len(grades) != len(TIERS):
            continue
        item = labels[identifier]
        label, calls, group = replay(grades)
        groups[group] += 1
        row = dict(id=identifier, split=item['split'], grades=grades, group=group, calls=calls,
                   cascade=label, three_tier=item['label'])
        rows.append(row)
        for tier, actual in grades.items():
            expected = item['correct_' + tier]
            if actual is not expected:
                grade_diffs.append(dict(id=identifier, tier=tier, raw=actual, snapshot=expected))
        if label != item['label']:
            reason = {'suffix-unknown': 'Three-tier requires a grade after first success',
                      'prefix-unknown': 'Required grade missing before decision',
                      'assigned': 'Full raw grades disagree with exported label'}[group]
            mismatches.append(dict(row, reason=reason))

    n = len(rows)
    if not n or sum(r['three_tier'] is not None for r in rows) != meta['assigned_rows']:
        raise ValueError('Incomplete coverage of exported labels')
    used = sum(r['calls'] for r in rows)
    summary = dict(snapshot=snapshot.parent.name, labels_sha256=meta['label_sha256'],
                   ledger_sha256=sha256(ledger.read_bytes()).hexdigest(), complete_slots=slots,
                   complete_ids=n, groups=groups, split_counts=Counter(r['split'] for r in rows),
                   assigned_with_correct=sum(r['group']=='assigned' and True in r['grades'].values() for r in rows),
                   assigned_all_wrong=sum(r['cascade']==3 for r in rows),
                   matched_labels=sum(r['cascade'] is not None and r['cascade']==r['three_tier'] for r in rows),
                   both_unknown=sum(r['cascade'] is None and r['three_tier'] is None for r in rows),
                   mismatch_count=len(mismatches), mismatches=mismatches, grade_diffs=grade_diffs,
                   call_basis='Completed generations replayed once per tier, excluding retries and metadata',
                   all_calls=savings(3*n, used), cloud_calls=savings(2*n, used-n))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(dict(summary, rows=rows), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary))
    return int(bool(mismatches or grade_diffs))


if __name__ == '__main__':
    sys.exit(main())
