"""Offline AP8302 bridge. Pass --train TRAIN.jsonl --pairs RUN/pairs.jsonl --output NEW.json.

With sibling selection.json, scope coverage to that manifest (even IDs with no
responses). Otherwise TRAIN must be the explicit train-only review cohort.
Read sibling rejected.jsonl only to account for failed slots, never as proposals.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.cache_eval import _unique_json_object
from eval.cache_pair_review import build_pair_packet, export_pair_packet, validate_pair_packet
from scripts.live_cache_paraphrase_pairs import KINDS, check_pair, digest


def _object(text):
    row = json.loads(text, object_pairs_hook=_unique_json_object)
    if not isinstance(row, dict):
        raise ValueError('Expected JSON object')
    return row


def _rows(raw):
    return [_object(line) for line in raw.decode('utf-8').split('\n') if line.strip()]


def _cohort(raw, manifest, input_hash):
    train = {}
    for row in _rows(raw):
        if (any(not isinstance(row.get(k), str) or not row[k].strip()
                for k in ('id', 'source', 'group_id', 'question')) or row['id'] in train):
            raise ValueError('Invalid train fields or duplicate ID')
        # AP8302 accepts split-less exports; only allow this with a bound manifest.
        if row.get('split', 'train' if manifest is not None else None) != 'train':
            raise ValueError('Expected train split')
        train[row['id']] = row
    if not train:
        raise ValueError('Empty train file')
    if manifest is None:
        return train
    selected = manifest.get('selected')
    if (manifest.get('split') != 'train' or manifest.get('input_sha256') != input_hash
            or not isinstance(selected, list) or not selected or manifest.get('count') != len(selected)):
        raise ValueError('Invalid selection or train hash')
    cohort = {}
    for item in selected:
        if not isinstance(item, dict) or not isinstance(item.get('id'), str):
            raise ValueError('Invalid selection record')
        key = item['id']
        base = train.get(key)
        if (not base or key in cohort or item.get('source') != base['source']
                or item.get('group_id') != base['group_id']
                or item.get('question_sha256') != digest(base['question'])):
            raise ValueError('Selection identity mismatch')
        cohort[key] = base
    return cohort


def _failure(row, base, input_hash):
    for key in ('source', 'group_id'):
        if row.get(key) != base[key]:
            return key
    if row.get('split') != 'train':
        return 'split'
    if row.get('input_sha256') != input_hash:
        return 'input_sha256'
    if row.get('original_sha256') != digest(base['question']):
        return 'original_sha256'
    text = row.get('text')
    if not isinstance(text, str) or row.get('text_sha256') != digest(text):
        return 'text_sha256'
    check = check_pair(base['question'], text, row['pair_type'])
    if not check['passed'] or row.get('check') != check or row['check']['passed'] is not True:
        return 'check'
    return None


def build_review_packet(train_path, pairs_path):
    """Return (packet or None, audit). Reject every copy of ambiguous slots."""
    raw = Path(train_path).read_bytes()
    input_hash = hashlib.sha256(raw).hexdigest()
    path = Path(pairs_path)
    selection = path.with_name('selection.json')
    manifest = _object(selection.read_text(encoding='utf-8')) if selection.exists() else None
    bases = _cohort(raw, manifest, input_hash)
    pairs = _rows(path.read_bytes())
    rejected = path.with_name('rejected.jsonl')
    failures = _rows(rejected.read_bytes()) if rejected.exists() else []
    reasons = Counter()
    slots = {}
    provider_errors = 0
    for rows, upstream in ((pairs, False), (failures, True)):
        for row in rows:
            key, kind = row.get('id'), row.get('pair_type')
            if not isinstance(key, str) or key not in bases:
                reasons['id'] += 1
            elif upstream and kind is None and row.get('reason') == 'provider_or_json_error':
                provider_errors += 1
            elif kind not in KINDS:
                reasons['pair_type'] += 1
            else:
                slots.setdefault((key, kind), []).append((row, upstream))

    proposals = []
    counts = {kind: dict(accepted=0, missing=0, rejected=0) for kind in KINDS}
    for key, base in bases.items():
        for kind in KINDS:
            entries = slots.get((key, kind), [])
            if not entries:
                counts[kind]['missing'] += 1
                continue
            row, upstream = entries[0]
            if len(entries) > 1:
                reason = 'duplicate'
            elif upstream:
                reason = 'upstream_rejection'
            else:
                reason = _failure(row, base, input_hash)
            if reason:
                counts[kind]['rejected'] += 1
                reasons[reason] += len(entries)
                continue
            counts[kind]['accepted'] += 1
            provenance = {k: row[k] for k in ('group_id', 'input_sha256', 'original_sha256',
                                               'text_sha256', 'check')}
            proposals.append(dict(pair_id=f'{key}:{kind}', base_id=key, base_question=base['question'],
                                  query_question=row['text'], source=base['source'], split='train',
                                  proposed_label=kind, provenance=provenance))

    packet = build_pair_packet(proposals) if proposals else None
    reviewed = validate_pair_packet(packet)['reviewed_rows'] if packet else 0
    audit = dict(input_sha256=input_hash, originals=len(bases), by_type=counts,
                 accepted_pairs=len(proposals), reviewed_rows=reviewed,
                 missing_pairs=sum(c['missing'] for c in counts.values()),
                 rejected_pairs=sum(c['rejected'] for c in counts.values()),
                 rejected_rows=sum(reasons.values()), rejected_rows_by_reason=dict(reasons),
                 provider_error_rows=provider_errors, packet_hash=packet['packet_hash'] if packet else None)
    return packet, audit


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('train', 'pairs', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args(argv)
    packet, audit = build_review_packet(args.train, args.pairs)
    if packet:
        export_pair_packet(packet, args.output)
    print(json.dumps(audit, sort_keys=True))
    return 0 if packet else 1


if __name__ == '__main__':
    raise SystemExit(main())
