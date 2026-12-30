"""Offline C3 val agreement. --human and --judge are AP10101 output directories.

Use the original packet and coverage files byte-for-byte. Import manifests bind
those files to ratings, but do not authenticate reviewers or their source sheets.
"""
import argparse
from collections import Counter
from hashlib import sha256
from pathlib import Path
import re
import sys

if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.tutor_review_packet import (
    _json, build_tutor_review_packet, compute_packet_agreement, parse_review_json,
    validate_tutor_review_packet,
)
from scripts.build_tutor_val_review_packet import MODES
from scripts.import_tutor_val_blind_ratings import validate_coverage


def _read(path, hashes, name, container=dict):
    raw = path.read_bytes()
    hashes[name] = sha256(raw).hexdigest()
    value = parse_review_json(raw)
    if not isinstance(value, container):
        raise ValueError(f'Invalid {name} container')
    return value


def _imported(directory, kind, hashes, metadata, counts):
    manifest = _read(directory / 'manifest.json', hashes, kind + '_manifest')
    rows = _read(directory / 'ratings.json', hashes, kind + '_ratings', list)
    inputs = manifest.get('input_sha256')
    if (not isinstance(inputs, dict)
            or set(inputs) != {'packet', 'coverage', 'sheet', 'mapping', 'reference_mapping'}
            or not all(isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v)
                       for v in inputs.values())):
        raise ValueError('Incomplete import provenance')
    # Independently shuffled mappings and differently formatted trusted copies
    # are valid. Only the packet and coverage bytes must match across imports.
    expected = {
        **metadata, 'schema': 'tutor-val-blind-ratings-v1',
        'input_sha256': {**inputs, 'packet': hashes['packet'], 'coverage': hashes['coverage']},
        'ratings_sha256': hashes[kind + '_ratings'], 'n_ratings': sum(counts.values()),
        'by_mode': dict(counts), 'by_reviewer_kind': {kind: len(rows)},
    }
    if len(rows) != expected['n_ratings'] or _json(manifest) != _json(expected):
        raise ValueError(f'Invalid {kind} ratings manifest')
    return rows, inputs['sheet']


def _empty_mode(total):
    # The packet wrapper rejects empty configs. Preserve the metric schema,
    # with zero pairs and no estimate, rather than inventing a rating.
    def empty(stats):
        return {key: 0 if key == 'n_pairs' else None for key in stats}

    return {'n_samples': 0, 'overall': empty(total['overall']),
            'by_criterion': {k: empty(v) for k, v in total['by_criterion'].items()},
            'same_family_bias_note': total['same_family_bias_note']}


def parse_review_args(argv, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument('--packet', type=Path, required=True)
    parser.add_argument('--coverage', '--audit', type=Path, required=True)
    parser.add_argument('--human', '--human-dir', type=Path, required=True)
    parser.add_argument('--judge', '--judge-dir', type=Path, required=True)
    parser.add_argument('--rubric-version', default='week05-v1')
    parser.add_argument('--output', type=Path, required=True, help='New directory only')
    return parser.parse_args(argv)


def load_review_inputs(args):
    """Check the shared seals and manifests; callers must still validate rating rows."""
    hashes = {}
    packet = _read(args.packet, hashes, 'packet')
    validate_tutor_review_packet(packet)
    coverage = _read(args.coverage, hashes, 'coverage')
    validate_coverage(packet, coverage, args.rubric_version)
    payloads = [item['payload'] for item in packet['items']]
    if not payloads:
        raise ValueError('No eligible responses')
    counts = Counter(row['mode'] for row in payloads)
    metadata = {'split': 'val', 'config': 'C3', 'rubric_version': args.rubric_version,
                'packet_hash': packet['packet_hash']}
    human, human_sheet = _imported(args.human, 'human', hashes, metadata, counts)
    judge, judge_sheet = _imported(args.judge, 'judge', hashes, metadata, counts)
    if human_sheet == judge_sheet:
        raise ValueError('Distinct reviewer sheets required')

    scope = {k: coverage[k] for k in ('expected_ids', 'expected_invocations', 'observed',
                                      'eligible', 'paired_ids', 'missing', 'errors', 'counts')}
    scope['eligible_by_mode'] = {mode: counts[mode] for mode in MODES}
    return {**metadata, 'input_sha256': hashes, 'coverage': scope}, packet, human, judge


def main(argv=None):
    args = parse_review_args(argv, __doc__)
    metadata, packet, human, judge = load_review_inputs(args)
    scope = metadata['coverage']
    payloads = [item['payload'] for item in packet['items']]
    # Validate both complete sets against the original seal before slicing.
    total = compute_packet_agreement(packet, human, judge, config='C3')
    by_mode = {}
    for mode in MODES:
        if not scope['eligible_by_mode'][mode]:
            by_mode[mode] = _empty_mode(total)
            continue
        subset = build_tutor_review_packet(
            [p for p in payloads if p['mode'] == mode], rubric_version=args.rubric_version)
        by_mode[mode] = compute_packet_agreement(
            subset, [r for r in human if r['mode'] == mode],
            [r for r in judge if r['mode'] == mode], config='C3')

    result = {
        **metadata, 'schema': 'tutor-val-agreement-v1', 'all': total, 'by_mode': by_mode,
        'same_family_bias_note': total['same_family_bias_note'],
        'limitations': 'Reviewer roles are asserted, not authenticated. Eligible responses only; '
                       'excluded invocations are not scores.',
    }
    content = _json(result) + '\n'
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (args.output / 'agreement.json').open('x', encoding='utf-8') as stream:
        stream.write(content)
    print(_json(scope))


def _entrypoint(argv=None):
    try:
        main(argv)
    except FileExistsError:
        raise SystemExit('Output already exists; choose a new directory.') from None
    except OSError:
        raise SystemExit('Cannot read inputs or write agreement; check paths and permissions.') from None
    except (ValueError, TypeError, KeyError, RecursionError):
        raise SystemExit('Invalid review evidence; check packet, coverage and both imports.') from None


if __name__ == '__main__':
    _entrypoint()
