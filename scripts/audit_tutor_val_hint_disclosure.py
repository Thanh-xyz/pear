"""Offline AP9993 packet + coverage.json -> redacted val triage (never ratings)."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.tutor_hint_disclosure import triage_tutor_hint_disclosure
from eval.tutor_review_packet import load_tutor_review_packet
from scripts import build_tutor_val_review_packet as source


ERRORS = ('verify_failed', 'runner_error', 'verify_unknown', 'post_verify_error',
          'unknown_outcome', 'missing_final_text')


def _check_coverage(packet, audit):
    questions = source._load_panel()
    scope = {qid: [q.get(k) for k in source.SCOPE_FIELDS] for qid, q in questions.items()}
    rows = audit.get('by_id')
    inputs = audit.get('inputs')
    version = audit.get('rubric_version')
    if (not isinstance(rows, dict) or rows.keys() != questions.keys()
            or not isinstance(inputs, dict) or not inputs.keys() <= set(source.MODES)
            or not source._text(version)):
        raise ValueError('Invalid AP9993 panel or metadata')

    eligible = set()
    counts = Counter()
    paired = 0
    for qid, row in rows.items():
        if not isinstance(row, dict) or set(row) != {*source.MODES, 'paired'}:
            raise ValueError('Invalid AP9993 mode grid')
        for mode in source.MODES:
            status = row[mode]
            if (status not in ('eligible', 'missing', *ERRORS)
                    or (status != 'missing' and mode not in inputs)):
                raise ValueError('Invalid AP9993 mode status')
            counts[status] += 1
            if status == 'eligible':
                eligible.add((qid, mode))
        both = all(row[m] == 'eligible' for m in source.MODES)
        if row['paired'] is not both:
            raise ValueError('Invalid AP9993 paired flag')
        paired += both

    expected = dict(split='val', config='C3', panel_manifest_sha256=source.MANIFEST_SHA256,
                    scope_sha256=source._digest(scope), packet_hash=packet['packet_hash'],
                    expected_ids=20, expected_invocations=40, observed=40-counts['missing'],
                    eligible=len(eligible), missing=counts['missing'], paired_ids=paired,
                    errors=sum(counts[k] for k in ERRORS), counts=dict(counts))
    if source._digest({k: audit.get(k) for k in expected}) != source._digest(expected):
        raise ValueError('AP9993 audit hash, scope or totals mismatch')
    for item in packet['items']:
        p = item['payload']
        key = p['id'], p['mode']
        if (key not in eligible or p['config'] != 'C3' or p['rubric_version'] != version
                or p['question'] != questions[p['id']]['question']
                or p['gold_answer'] != questions[p['id']]['gold']):
            raise ValueError('Packet differs from audited panel')
        eligible.remove(key)
    if eligible:
        raise ValueError('Packet missing eligible items')
    return rows


def diagnose(packet_path: Path, audit_path: Path) -> dict:
    packet = load_tutor_review_packet(packet_path)
    raw = audit_path.read_bytes()
    audit = source._object(raw)
    rows = _check_coverage(packet, audit)
    result = triage_tutor_hint_disclosure(packet)
    hints = {r['id']: r for r in result['records'] if r['mode'] == 'hint'}
    repeated = {f['id'] for f in result['findings'] if f['present_in_question']}
    coverage = {}
    for mode in source.MODES:
        counts = Counter(row[mode] for row in rows.values())
        coverage[mode] = dict(expected=len(rows), eligible=counts['eligible'],
                              missing=counts['missing'], errors=sum(counts[k] for k in ERRORS),
                              status_counts=dict(counts))
    coverage['full']['out_of_scope'] = result['n_out_of_scope']
    coverage['hint'].update(scanned=result['n_eligible'], unscannable=result['n_unscannable'])

    by_id = []
    warnings = Counter()
    for qid, row in sorted(rows.items()):
        hint = hints.get(qid, {})
        status = hint.get('status', 'unavailable')
        matches = hint['n_findings'] if status == 'scanned' else None
        warning = None
        if matches:
            warning = 'literal_also_in_question' if qid in repeated else 'literal_match'
        elif status in ('unsupported', 'unknown'):
            warning = hint['reason']
        if warning:
            warnings[warning] += 1
        by_id.append(dict(id=qid, **row, scan=status, matches=matches, warning=warning))
    return dict(schema='tutor-val-disclosure-v1', review_status='not_reviewed',
                limitation='Literal heuristic only; no match does not rule out disclosure. '
                           'Matches can be incidental. Not human review or a quality verdict.',
                matching=result['matching'], packet_hash=packet['packet_hash'],
                audit_sha256=sha256(raw).hexdigest(), panel_manifest_sha256=source.MANIFEST_SHA256,
                by_mode=coverage, by_id=by_id, warning_id_counts=dict(warnings),
                n_findings=result['n_findings'], n_with_candidates=result['n_with_candidates'],
                manual_review_ids=[r['id'] for r in by_id if r['warning']])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('packet', 'audit', 'output'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args(argv)
    report = diagnose(args.packet, args.audit)
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2, sort_keys=True)
        stream.write('\n')


if __name__ == '__main__':
    main()
