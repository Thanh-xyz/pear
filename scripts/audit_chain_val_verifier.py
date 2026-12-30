"""Offline audit of final Verify versus final grade on the pinned AP9403 val panel."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.chain_retry_trajectories import summarize_chain_retry_trajectories
from scripts import summarize_chain_val_panel as panel


CONFIGS = ('C2', 'C2-mix')


def _fraction(numerator, denominator):
    return {'numerator': numerator, 'denominator': denominator,
            'rate': numerator / denominator if denominator else None}


def _counts(records, expected, step_errors):
    valid = [r for r in records if not r.get('error') and r['id'] not in step_errors]
    # The trajectory summarizer has already validated both fields as bool or null.
    pairs = [(r.get('verify_passed'), r.get('correct')) for r in valid]
    matrix = {
        name: {grade: pairs.count((v, g)) for grade, g in [('correct', True), ('incorrect', False)]}
        for name, v in [('pass', True), ('reject', False)]
    }
    false_pass = matrix['pass']['incorrect']
    return {
        'expected': expected, 'observed': len(records), 'missing': expected - len(records),
        'errors': len(records) - len(valid),
        'verdict_null': sum(v is None for v, g in pairs),
        'grade_null': sum(g is None for v, g in pairs),
        'both_null': pairs.count((None, None)),
        'paired': sum(sum(row.values()) for row in matrix.values()),
        'matrix': matrix, 'false_pass': false_pass,
        'false_pass_among_graded_passes': _fraction(false_pass, sum(matrix['pass'].values())),
        'false_pass_among_verdicts_on_incorrect': _fraction(false_pass, false_pass + matrix['reject']['incorrect']),
    }


def _summary(cfg, group, labels, fingerprint, mode, bound):
    records = list(group.values())
    # Validate public outcomes even for aggregate-only checkpoints. Never export
    # individual traces (including user-controlled step names or error strings).
    summary = summarize_chain_retry_trajectories(records)
    traces = summary['trajectories']
    step_errors = {t['id'] for t in traces if t['step_errors']}
    return {
        'config': cfg, 'manifest_sha256': fingerprint, 'tutor_mode': mode,
        'scope_binding': ('no_records' if not records else 'sidecar' if fingerprint in bound
                          else 'fingerprint_only'),
        **_counts(records, len(labels), step_errors),
        'by_label': {
            str(label): _counts([r for r in records if r['label'] == label],
                                sum(v == label for v in labels.values()), step_errors)
            for label in (2, 3)
        },
        'trace_coverage': {
            'observed': summary['n_total'], 'missing_trace': sum(t['trace_missing'] for t in traces),
            'complete': sum(t['trace_coverage_complete'] for t in traces),
            'with_findings': sum(bool(t['findings']) for t in traces),
            'step_errors_without_record_error': sum(not group[qid].get('error') for qid in step_errors),
            'terminal_counts': summary['terminal_counts'],
        },
    }


def audit(checkpoints, *, simulated: bool, directory=panel.panel.PACKET):
    if type(simulated) is not bool:
        raise ValueError('Declare simulated explicitly')
    info, labels, scope_sha = panel._panel(Path(directory))
    groups, fps, modes, sources, bound = panel._read(map(Path, checkpoints), labels, scope_sha)
    if any(group for cfg, group in groups.items() if cfg not in CONFIGS):
        raise ValueError('Only C2 and C2-mix records are allowed')
    return {
        'simulated': simulated, 'panel': info, 'checkpoints': sources,
        'definitions': {
            'scope_binding': 'fingerprint_only checks panel IDs, labels, split and fingerprint consistency; '
                             'only a sidecar binds the runner question/gold scope.',
            'matrix': 'Final verify_passed x final correct only. No regrading or intermediate inference.',
            'coverage': 'expected = missing + errors + verdict_null + grade_null - both_null + paired. '
                        'Errors include record or trace step failures. Null verdict has no inferred cause.',
            'rates': 'False pass = pass with incorrect grade. Rates are null for empty denominators.',
            'trace_coverage': 'Observed records only. Complete means nonempty traces with matching total_calls; '
                              'not proof of valid structure. Missing traces do not imply missing verdicts.',
        },
        'rows': [_summary(cfg, groups[cfg], labels, fps.get(cfg), modes.get(cfg), bound) for cfg in CONFIGS],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', type=Path, default=panel.panel.PACKET)
    parser.add_argument('--checkpoint', action='append', type=Path, default=[], help='Repeat for shards')
    parser.add_argument('--output', type=Path, required=True, help='New JSON file only')
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument('--simulated', '--fixture', action='store_true')
    kind.add_argument('--real', action='store_true', help='Caller declares non-simulated inputs')
    args = parser.parse_args(argv)
    for path in args.checkpoint:
        if args.output.resolve() in (path.resolve(), Path(str(path) + '.manifest.json').resolve()):
            parser.error('Output cannot be a checkpoint or sidecar')
    report = audit(args.checkpoint, directory=args.panel, simulated=args.simulated)
    raw = (json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode('utf-8')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as stream:
        stream.write(raw)
    print(f'{sha256(raw).hexdigest()}  {args.output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
