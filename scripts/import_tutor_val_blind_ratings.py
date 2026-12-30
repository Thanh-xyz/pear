"""Offline AP10003 import. Keep all inputs and unblinded outputs private.

Supply an independently retained reference mapping. Reviewer kind is an
assertion, not authentication; use fixture for synthetic scores.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.tutor_blind_review import import_blind_ratings
from eval.tutor_review_packet import _json, parse_review_json, validate_tutor_review_packet
from scripts.export_tutor_val_blind_sheet import validate_coverage


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet', type=Path, required=True)
    parser.add_argument('--coverage', '--audit', type=Path, required=True)
    parser.add_argument('--mapping', type=Path, required=True)
    parser.add_argument('--reference-mapping', type=Path, required=True)
    parser.add_argument('--sheet', '--returned-sheet', type=Path, required=True)
    parser.add_argument('--reviewer-kind', choices=('fixture', 'human', 'judge'), required=True)
    parser.add_argument('--rubric-version', default='week05-v1')
    parser.add_argument('--output', type=Path, required=True, help='New directory only')
    args = parser.parse_args(argv)

    if args.mapping.samefile(args.reference_mapping):
        raise ValueError('A separate trusted reference is required')
    hashes = {}

    def read(name, expected_type=dict):
        data = getattr(args, name).read_bytes()
        hashes[name] = sha256(data).hexdigest()
        value = parse_review_json(data)
        if not isinstance(value, expected_type):
            raise ValueError(f'Invalid {name} container')
        return value

    packet = read('packet')
    validate_tutor_review_packet(packet)
    coverage = read('coverage')
    validate_coverage(packet, coverage, args.rubric_version)
    if not packet['items']:
        raise ValueError('No eligible responses to rate')
    ratings = import_blind_ratings(
        packet, read('mapping'), read('sheet', list), reviewer_kind=args.reviewer_kind,
        reference_mapping=read('reference_mapping'))
    content = (_json(ratings) + '\n').encode('utf-8')
    summary = {'n_ratings': len(ratings),
               'by_mode': dict(Counter(r['mode'] for r in ratings)),
               'by_reviewer_kind': dict(Counter(r['reviewer_kind'] for r in ratings))}
    manifest = {**summary, 'schema': 'tutor-val-blind-ratings-v1',
                'split': 'val', 'config': 'C3', 'rubric_version': args.rubric_version,
                'packet_hash': packet['packet_hash'], 'input_sha256': hashes,
                'ratings_sha256': sha256(content).hexdigest()}
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (args.output / 'ratings.json').open('xb') as stream:
        stream.write(content)
    with (args.output / 'manifest.json').open('x', encoding='utf-8') as stream:
        stream.write(_json(manifest) + '\n')
    print(json.dumps(summary))


def _entrypoint(argv=None):
    # Validation and filesystem errors can include private values or paths.
    # Keep main() exceptions available to in-process callers, not CLI logs.
    try:
        main(argv)
    except FileExistsError:
        raise SystemExit('Output already exists; choose a new directory.') from None
    except OSError:
        raise SystemExit('Cannot read inputs or write ratings; check paths and permissions.') from None
    except (ValueError, TypeError, RecursionError):
        raise SystemExit('Invalid review evidence; check packet, coverage, mappings and sheet.') from None


if __name__ == '__main__':
    _entrypoint()
