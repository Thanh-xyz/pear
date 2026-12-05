"""Compose disjoint physical response sources, validating each original ledger.

No raw concatenation, changed record numbering, or cross-source last-write-wins.
"""
from hashlib import sha256
import json
from pathlib import Path
import re

import pandas as pd
from src.labeling import TIERS, build_labels, read_jsonl_strict, validate_contract


def build_labels_from_manifest(dataset, identity, manifest_path, *, contract,
                               scope_ids=None, apply_manual=False):
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text())
    validate_contract(contract, identity)
    if (not isinstance(manifest, dict) or manifest.get('schema_version') != 'response-sources-v1'
            or any(manifest.get(k) != v for k, v in identity.items())):
        raise ValueError('Response source manifest schema/dataset identity mismatch')
    sources = manifest.get('sources')
    if not isinstance(sources, list) or not sources:
        raise ValueError('Response source manifest must contain sources')
    labels, summary, _ = build_labels(dataset, identity, {}, contract=contract, scope_ids=scope_ids)
    by_id = {r['id']: r for r in labels.to_dict('records')}
    all_ids = set(pd.DataFrame(dataset)['id'])
    seen_sources, claimed = set(), set()
    findings, source_summaries = [], []
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError('Response source must be an object')
        sid, tier = source.get('source_id'), source.get('tier')
        ids = source.get('ids')
        if (not isinstance(sid, str) or not sid or sid in seen_sources or tier not in TIERS
                or not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids)
                or len(set(ids)) != len(ids) or set(ids) - all_ids):
            raise ValueError('Invalid/duplicate source ID, tier or declared IDs')
        seen_sources.add(sid)
        if any((tier, i) in claimed for i in ids):
            raise ValueError('Overlapping physical sources for the same tier/ID')
        claimed.update((tier, i) for i in ids)
        def resolve(key):
            value = source.get(key)
            if not isinstance(value, str) or not value.strip():
                raise ValueError('Missing response source ' + key)
            return (manifest_path.parent / value).resolve()
        path = resolve('path')
        digest = source.get('sha256')
        if (not path.is_file() or not re.fullmatch('[0-9a-f]{64}', str(digest))
                or sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError('Response source file hash drift/missing file')
        rows = read_jsonl_strict(path)
        if set(r.get('id') for r in rows) != set(ids):
            raise ValueError('Response source actual/declared IDs differ')
        review = None
        if apply_manual and source.get('manual_review_ledger') is not None:
            review = resolve('manual_review_ledger')
            if (not review.is_file() or sha256(review.read_bytes()).hexdigest()
                    != source.get('manual_review_sha256')):
                raise ValueError('Response source manual ledger hash drift/missing file')
        frame, info, issues = build_labels(dataset, identity, {tier: rows}, contract=contract,
                    scope_ids=ids, manual_review_path=review, response_paths={tier: path},
                    include_provenance=True)
        for row in frame.to_dict('records'):
            if row['id'] not in by_id:
                continue
            target = by_id[row['id']]
            target.update({k: v for k, v in row.items() if k.endswith('_' + tier)})
            target.update({f'response_source_id_{tier}': sid,
                           f'response_source_path_{tier}': str(path),
                           f'raw_response_file_sha256_{tier}': digest})
        findings.extend(dict(f, response_source_id=sid, response_source_path=str(path)) for f in issues)
        source_summaries.append(dict(source_id=sid, tier=tier, sha256=digest,
                                    manual_applied=review is not None, summary=info))
    result = []
    for row in by_id.values():
        complete = all(row[f'response_status_{t}'] == 'valid' for t in TIERS)
        row['label'] = next((i for i, t in enumerate(TIERS) if row[f'correct_{t}']), 3) if complete else None
        row['label_status'] = 'assigned' if complete else 'missing_valid_response'
        row['need_strong'] = row['label'] >= 2 if complete else None
        result.append(row)
    labels = pd.DataFrame(result)
    labels['label'] = pd.array(labels['label'], dtype='Int64')
    labels['need_strong'] = pd.array(labels['need_strong'], dtype='boolean')
    for tier in TIERS:
        labels[f'correct_{tier}'] = pd.array(labels[f'correct_{tier}'], dtype='boolean')
    assigned = labels['label'].notna()
    per_tier = {}
    for tier in TIERS:
        parts = [s['summary']['per_tier'][tier] for s in source_summaries if s['tier'] == tier]
        valid = int(labels[f'response_status_{tier}'].eq('valid').sum())
        per_tier[tier] = dict(response_records=sum(p['response_records'] for p in parts),
                             valid_records=sum(p['valid_records'] for p in parts),
                             valid_unique_ids=sum(p['valid_unique_ids'] for p in parts),
                             scope_valid_ids=valid, scope_missing_ids=len(labels)-valid)
    summary.update(assigned_rows=int(assigned.sum()), unknown_rows=int((~assigned).sum()),
        per_tier=per_tier, response_findings=len(findings),
        response_findings_in_scope=sum(f['id'] in by_id for f in findings),
        finding_ids=len({f['id'] for f in findings}),
        label_counts={str(int(k)):int(v) for k,v in labels['label'].dropna().value_counts().items()},
        nonmonotonic_local_correct_pro_wrong=int((labels.loc[assigned,'correct_local'] &
            ~labels.loc[assigned,'correct_pro']).sum()) if assigned.any() else None,
        nonmonotonic_denominator=int(assigned.sum()),
        response_sources=source_summaries,
        response_manifest_sha256=sha256(manifest_path.read_bytes()).hexdigest(),
        manual_mode='explicit_per_source' if apply_manual else 'raw',
        grading='per-source hash-bound manual snapshots + automatic' if apply_manual else 'automatic')
    return labels, summary, findings
