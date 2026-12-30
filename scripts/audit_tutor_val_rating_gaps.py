"""Offline C3 val signed gaps (judge minus human), not a Tutor benchmark.

Use the same packet, coverage and AP10101 import directories as AP10201.
Writes aggregate rating_gaps.json only; no reviewer or blind sheet identifiers.
"""
from collections import Counter
from pathlib import Path
import sys

if __name__ == '__main__' and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.chain_eval import _validate_rubric_score
from eval.tutor_review_packet import RUBRIC_CRITERIA, _json, agreement_records
from scripts.summarize_tutor_val_agreement import MODES, load_review_inputs, parse_review_args


def _index(packet, ratings, kind):
    # agreement_records checks the entire (config, id, mode, payload_hash)
    # binding, uniqueness and completeness, but delegates numeric validation.
    rows = agreement_records(packet, ratings, config='C3', reviewer_kind=kind)
    for row in rows:
        for criterion in RUBRIC_CRITERIA:
            _validate_rubric_score(row[criterion], criterion)
    return {(row['id'], row['mode']): row for row in rows}


def _stats(gaps):
    counts = Counter(gaps)
    n = sum(counts.values())
    if not counts.keys() <= set(range(-4, 5)):
        raise ValueError('Invalid rubric gap')
    events = {
        'equal': counts[0],
        'judge_higher': sum(v for d, v in counts.items() if d > 0),
        'judge_lower': sum(v for d, v in counts.items() if d < 0),
        'abs_ge_2': sum(v for d, v in counts.items() if abs(d) >= 2),
    }
    return {
        'n_pairs': n, 'histogram': {str(d): counts[d] for d in range(-4, 5)},
        **events, 'rates': {k: v / n if n else None for k, v in events.items()},
        'mae': sum(abs(d) * v for d, v in counts.items()) / n if n else None,
    }


def main(argv=None):
    args = parse_review_args(argv, __doc__)
    metadata, packet, human, judge = load_review_inputs(args)
    left = _index(packet, human, 'human')
    right = _index(packet, judge, 'judge')

    def group(mode=None):
        keys = [key for key in left if mode is None or key[1] == mode]
        return {'n_samples': len(keys), 'by_criterion': {
            c: _stats(right[key][c] - left[key][c] for key in keys)
            for c in RUBRIC_CRITERIA}}

    result = {
        **metadata, 'schema': 'tutor-val-rating-gaps-v1', 'gap': 'judge_minus_human',
        'all': group(), 'by_mode': {mode: group(mode) for mode in MODES},
        'same_family_bias_note': 'A judge from the same model family as the Tutor may be biased.',
        'limitations': 'Reviewer roles are asserted, not authenticated. Only eligible responses '
                       'are scored. Synthetic examples are not evidence of Tutor performance.',
    }
    content = _json(result) + '\n'
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with (args.output / 'rating_gaps.json').open('x', encoding='utf-8') as stream:
        stream.write(content)
    print(_json(metadata['coverage']))


def _entrypoint(argv=None):
    try:
        main(argv)
    except FileExistsError:
        raise SystemExit('Output already exists; choose a new directory.') from None
    except OSError:
        raise SystemExit('Cannot read inputs or write rating gaps.') from None
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        raise SystemExit('Invalid review evidence; check packet, coverage and both imports.') from None


if __name__ == '__main__':
    _entrypoint()
