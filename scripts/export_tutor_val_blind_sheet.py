"""Offline AP9993 export. Share only sheet.json; keep private/ and inputs local."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.tutor_blind_review import (
    build_blind_review, export_blind_mapping, export_blind_sheet, validate_blind_mapping,
)
from eval.tutor_review_packet import load_tutor_review_packet
from scripts import build_tutor_val_review_packet as source


STATUSES = ('eligible', 'missing', 'verify_failed', 'runner_error', 'verify_unknown',
            'post_verify_error', 'unknown_outcome', 'missing_final_text')


def validate_coverage(packet, audit, rubric_version):
    """Check AP9993 coverage against the pinned panel and already validated packet."""
    questions = source._load_panel()
    scope = {qid: [q.get(k) for k in source.SCOPE_FIELDS] for qid, q in questions.items()}
    by_id = audit.get('by_id')
    inputs = audit.get('inputs')
    if (not isinstance(by_id, dict) or by_id.keys() != questions.keys()
            or not isinstance(inputs, dict) or not set(inputs) <= set(source.MODES)
            or not source._text(rubric_version)):
        raise ValueError('Invalid AP9993 panel, inputs or rubric version')

    counts = Counter()
    eligible = set()
    paired = 0
    for qid, row in by_id.items():
        if not isinstance(row, dict) or set(row) != {*source.MODES, 'paired'}:
            raise ValueError('Invalid AP9993 coverage row')
        for mode in source.MODES:
            status = row[mode]
            if status not in STATUSES or (mode not in inputs and status != 'missing'):
                raise ValueError('Invalid AP9993 mode status')
            counts[status] += 1
            if status == 'eligible':
                eligible.add((qid, mode))
        both = all(row[m] == 'eligible' for m in source.MODES)
        if row['paired'] is not both:
            raise ValueError('Invalid AP9993 pairing')
        paired += both

    total = len(questions) * len(source.MODES)
    observed = total - counts['missing']
    expected = dict(panel_manifest_sha256=source.MANIFEST_SHA256,
                    scope_sha256=source._digest(scope), split='val', config='C3',
                    packet_hash=packet['packet_hash'], rubric_version=rubric_version,
                    expected_ids=len(questions), expected_invocations=total,
                    observed=observed, eligible=len(eligible), missing=counts['missing'],
                    errors=observed - len(eligible), paired_ids=paired, counts=dict(counts))
    # JSON comparison distinguishes bools/floats from integer counts.
    if source._digest({k: audit.get(k) for k in expected}) != source._digest(expected):
        raise ValueError('AP9993 metadata or counts mismatch')
    for item in packet['items']:
        p = item['payload']
        key = p['id'], p['mode']
        if (key not in eligible or p['config'] != 'C3' or p['rubric_version'] != rubric_version
                or p['question'] != questions[p['id']]['question']
                or p['gold_answer'] != questions[p['id']]['gold']):
            raise ValueError('Packet differs from eligible AP9981 panel')
        eligible.remove(key)
    if eligible:
        raise ValueError('Packet lacks eligible responses')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet', type=Path, required=True)
    parser.add_argument('--audit', '--coverage', type=Path, required=True)
    parser.add_argument('--rubric-version', default='week05-v1')
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True, help='New directory only')
    args = parser.parse_args(argv)
    packet = load_tutor_review_packet(args.packet)
    audit = source._object(args.audit.read_bytes())
    validate_coverage(packet, audit, args.rubric_version)
    _, mapping = build_blind_review(packet, seed=args.seed)
    validate_blind_mapping(packet, mapping)

    args.output.mkdir(parents=True, exist_ok=False)
    private = args.output / 'private'
    private.mkdir(mode=0o700)
    export_blind_mapping(packet, mapping, private / 'mapping.json')
    export_blind_sheet(packet, mapping, args.output / 'sheet.json')
    print(json.dumps({k: audit[k] for k in ('eligible', 'missing', 'errors', 'paired_ids')}))


if __name__ == '__main__':
    main()
