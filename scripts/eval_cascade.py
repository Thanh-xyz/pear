"""Read-only evaluation of frozen cascade ledgers or cascade/heldout exports.

Use --plan JOB/plan.json with --from-export FILE or --from-ledger JOB/ledger.sqlite.
JSON goes to stdout by default. Use --markdown for a report table instead.
"""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.collect_cascade import TIERS, _decision, decide_label
from src.collection_ledger import _digest


def ledger_rows(path, plan):
    if plan.get('collection_mode') != 'cascade':
        raise ValueError('Expected a dedicated cascade plan')
    if any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-journal')):
        raise ValueError('Use a closed, checkpointed ledger')
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro&immutable=1', uri=True)) as db:
        if dict(db.execute('SELECT key,value FROM meta'))['plan_sha256'] != _digest(plan):
            raise ValueError('Ledger plan mismatch')
        responses = {}
        for key, raw, digest in db.execute(
                "SELECT slot_key,response,response_sha256 FROM attempts WHERE state='complete'"):
            row = json.loads(raw)
            if key in responses or _digest(row) != digest or key != f"{row['id']}/{row['tier']}":
                raise ValueError('Invalid response evidence')
            responses[key] = row
        groups = {}
        for key, status, reason in db.execute('SELECT slot_key,status,reason FROM slots ORDER BY position'):
            identifier, tier = key.rsplit('/', 1)
            groups.setdefault(identifier, {})[tier] = (status, reason)
        http = db.execute('SELECT count(*) FROM http').fetchone()[0]
    rows = []
    for identifier, slots in groups.items():
        if set(slots) != set(TIERS):
            raise ValueError('Invalid slot group')
        grades, evidence = {}, {}
        for tier, (status, reason) in slots.items():
            response = responses.get(f'{identifier}/{tier}')
            grades[tier] = None
            if response is not None:
                evidence[tier] = _digest(response)
                key = f'correct_{tier}'
                if status == 'complete':
                    grades[tier] = (reason == f'{key}=1' if reason in (f'{key}=0', f'{key}=1')
                                    else response.get(key))
        label, state, _ = _decision(slots, grades)
        rows.append(dict(id=identifier, label=label, status=state, response_sha256=evidence,
                         slot_status={t: slots[t][0] for t in TIERS},
                         **{f'correct_{t}': grades[t] for t in TIERS}))
    return rows, http


def _dataset_splits(plan):
    """Resolve by exact string ID, never by position or the order of plan.splits."""
    if 'dataset_path' not in plan:
        return {}
    raw = Path(plan['dataset_path']).read_bytes()
    if sha256(raw).hexdigest() != plan['dataset_sha256']:
        raise ValueError('Dataset digest mismatch')
    splits = {}
    for line in raw.splitlines():
        item = json.loads(line)
        rid, split = item['id'], item['split']
        if rid in splits or split not in ('train', 'val', 'test'):
            raise ValueError('Duplicate ID or invalid dataset split')
        splits[rid] = split
    if not set(plan['ordered_ids']).issubset(splits):
        raise ValueError('Missing planned ID in dataset')
    return splits


def _valid_digest(value):
    return isinstance(value, str) and re.fullmatch('[0-9a-fA-F]{64}', value) is not None


def summarize(rows, plan):
    cascade = plan.get('collection_mode') == 'cascade'
    expected = set(plan['ordered_ids'])
    seen, labels, states, splits = set(), Counter(), Counter(), Counter()
    tiers = {t: dict(responses=0, graded=0, correct=0, skipped_cascade=0,
                     pending=0, mean_cost_usd=None) for t in TIERS}
    split_by_id = _dataset_splits(plan)
    skipped_ids = {}
    missing_evidence = Counter()
    for row in rows:
        rid = row['id']
        if rid in seen or rid not in expected:
            raise ValueError('Duplicate or unexpected ID')
        seen.add(rid)
        split = split_by_id.get(rid, row.get('split'))
        if row.get('split') is not None and row['split'] != split:
            raise ValueError('Split mismatch with dataset')
        provenance = row.get('provenance', row)
        for key in ('job_key', 'dataset_sha256', 'plan_sha256'):
            if key in provenance and provenance[key] != (_digest(plan) if key == 'plan_sha256' else plan[key]):
                raise ValueError(f'Mismatched {key}')
        state = row['status'] if cascade else row['label_status']
        label = row['label']
        slots = (row.get('slot_status') or {}) if cascade else {
            t: row.get(f'response_status_{t}') for t in TIERS}
        hashes = row.get('response_sha256') or {}
        skipped = [t for t in TIERS if slots.get(t) == 'skipped_cascade']
        if set(row.get('skipped', skipped)) != set(skipped):
            raise ValueError('Skipped tier mismatch')
        if skipped:
            skipped_ids[rid] = skipped
        grades = []
        for tier, counts in tiers.items():
            slot = slots.get(tier)
            digest = hashes.get(tier) if cascade else row.get(f'response_record_sha256_{tier}')
            observed = _valid_digest(digest) and (cascade or slot == 'valid')
            grade = row.get(f'correct_{tier}')
            if tier in skipped and (digest is not None or grade is not None):
                raise ValueError('Evidence on skipped tier')
            if grade is not None and type(grade) is not bool:
                raise ValueError('Invalid grade evidence')
            if not observed or (cascade and slot != 'complete'):
                grade = None
            counts['responses'] += observed
            counts['graded'] += grade is not None
            counts['correct'] += grade is True
            counts['pending'] += slot == 'pending'
            counts['skipped_cascade'] += tier in skipped
            grades.append(grade)
        if state == 'assigned':
            if type(label) is not int or label not in range(4):
                raise ValueError('Invalid assigned label')
            # Full heldout needs all three grades, even after an early success.
            required = min(label + 1, len(TIERS)) if cascade else len(TIERS)
            missing = [t for t, grade in zip(TIERS[:required], grades) if grade is None]
            if missing:
                missing_evidence.update(missing)
                states['incomplete'] += 1
                continue
            if label != decide_label(*grades):
                raise ValueError('Inconsistent assigned label')
            if cascade and skipped != list(TIERS[label + 1:]):
                raise ValueError('Unconfirmed skipped suffix')
            labels[str(label)] += 1
            splits[split or 'unspecified'] += 1
        elif label is not None:
            raise ValueError('Unexpected label on unresolved ID')
        elif state != 'unknown_review':
            state = 'incomplete'
        states[state] += 1
    states['incomplete'] += len(expected - seen)
    for counts in tiers.values():
        n = counts['graded']
        counts['accuracy'] = counts['correct'] / n if n else None
        counts['accuracy_reason'] = None if n else 'no_graded_responses'
    assigned = states['assigned']
    correct = assigned - labels['3']
    reason = None if assigned else ('missing_required_evidence' if missing_evidence else 'no_assigned_ids')
    return dict(protocol='cascade' if cascade else 'heldout_full', planned=len(expected),
                assigned=assigned, assigned_by_split=dict(splits), correct=correct,
                accuracy=correct / assigned if assigned else None, accuracy_reason=reason,
                missing_required_evidence_by_tier=dict(missing_evidence),
                unknown_review=states['unknown_review'], incomplete=states['incomplete'],
                label_counts={str(i): labels[str(i)] for i in range(4)},
                tiers=tiers, skipped_by_id=skipped_ids)


def markdown(report):
    def pct(value):
        return 'N/A' if value is None else f'{value:.2%}'

    yield f"### {report['protocol']} · {report['planned']} ID"
    yield ''
    yield (f"Accuracy (nhãn 0–2 / assigned) {report['correct']}/{report['assigned']} "
           f"({pct(report['accuracy'])}). Unknown_review {report['unknown_review']}. "
           f"Chưa đủ dữ liệu {report['incomplete']}.")
    yield ''
    if report['accuracy_reason']:
        yield f"Accuracy N/A — {report['accuracy_reason']}"
    yield 'Assigned (ID) ' + ', '.join(f'{k} = {v}' for k, v in report['assigned_by_split'].items())
    yield ''
    yield 'Nhãn (ID) ' + ', '.join(f'{k} = {v}' for k, v in report['label_counts'].items())
    yield ''
    yield '| Tier | Phản hồi có bằng chứng | Đúng / đã chấm | Accuracy | Bỏ qua | Pending |'
    yield '|---|---:|---:|---:|---:|---:|'
    for tier, c in report['tiers'].items():
        yield (f"| {tier} | {c['responses']} | {c['correct']} / {c['graded']} | "
               f"{pct(c['accuracy'])} | {c['skipped_cascade']} | {c['pending']} |")
    yield ''
    yield 'Chi phí chưa đánh giá. Tier bỏ qua không tham gia mẫu số. Heldout chỉ đếm phản hồi valid.'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--from-export', type=Path)
    source.add_argument('--from-ledger', type=Path)
    parser.add_argument('--markdown', action='store_true')
    args = parser.parse_args(argv)
    plan = json.loads(args.plan.read_bytes())
    path = args.from_export or args.from_ledger
    data_hash = sha256(path.read_bytes()).hexdigest()
    if args.from_export:
        if len(path.parent.name) == 64 and path.parent.name != data_hash:
            raise ValueError('Export digest mismatch')
        rows = [json.loads(line) for line in path.read_bytes().splitlines() if line.strip()]
        http = None
    else:
        rows, http = ledger_rows(path, plan)
    report = summarize(rows, plan)
    report.update(plan_sha256=_digest(plan), input_sha256=data_hash, http=http)
    print('\n'.join(markdown(report)) if args.markdown else json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
