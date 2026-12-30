"""Offline exact Solve repetition audit on the pinned AP9403 validation panel."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.chain_stagnation import LIMITATION, summarize_chain_stagnation
from scripts import summarize_chain_val_panel as panel


def _counts(traces, expected):
    kinds = Counter(f['kind'] for t in traces for f in t['findings'])
    sufficient = sum(t['sufficient_observation'] for t in traces)
    complete = sum(t['complete_observation'] for t in traces)
    positive = sum(bool(t['findings']) for t in traces)
    negative = sum(t['complete_observation'] and not t['findings'] for t in traces)
    return {
        'expected': expected, 'observed': len(traces), 'missing': expected - len(traces),
        'n_sufficient_observation': sufficient, 'n_complete_observation': complete,
        'sufficient_coverage': sufficient / expected, 'complete_coverage': complete / expected,
        'n_records_with_findings': positive, 'n_findings': sum(kinds.values()),
        'n_consecutive_repeat': kinds['consecutive_repeat'],
        'n_return_to_earlier': kinds['return_to_earlier'],
        'n_confirmed_no_repeat': negative, 'n_unknown': expected - positive - negative,
    }


def audit(checkpoints, *, simulated: bool, directory=panel.panel.PACKET):
    info, labels, groups, fps, modes, sources, bound = panel.load_checkpoints(
        checkpoints, simulated=simulated, directory=directory)
    rows = []
    for cfg, group in groups.items():
        fp = fps.get(cfg)
        if group and not simulated and fp not in bound:
            raise ValueError('Real checkpoints require a runner scope sidecar per fingerprint')
        # A runner sidecar binds scope, not provenance. Legacy unmarked rows
        # are accepted only under the caller's explicit --real declaration.
        if any(r.get('simulated', False) is not simulated for r in group.values()):
            raise ValueError('Missing or conflicting simulated provenance')
        traces = summarize_chain_stagnation(list(group.values()))['trajectories']
        rows.append({
            'config': cfg, 'manifest_sha256': fp, 'tutor_mode': modes.get(cfg),
            'scope_binding': ('no_records' if not group else 'sidecar' if fp in bound
                              else 'fingerprint_only'),
            **_counts(traces, len(labels)),
            'by_label': {
                str(label): _counts([t for t in traces if labels[t['id']] == label],
                                    sum(v == label for v in labels.values()))
                for label in (2, 3)
            },
        })
    return {
        'simulated': simulated, 'panel': info, 'checkpoints': sources, 'rows': rows,
        'limitation': LIMITATION,
        'definitions': {
            'simulated': 'Fixtures require simulated=true on every record. Real mode accepts unmarked '
                         'runner rows by caller declaration. Sidecars verify scope, not provenance.',
            'coverage': 'Comparable records with >=2 observed Solve texts / fixed expected. Complete '
                        'also requires all Solve slots observed and matching total_calls.',
            'n_unknown': 'Neither a witnessed repeat nor complete observation without repeats. '
                         'Includes missing records and direct C0/C1 without retry slots.',
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', type=Path, default=panel.panel.PACKET)
    parser.add_argument('--checkpoint', action='append', type=Path, default=[], help='Repeat for shards')
    parser.add_argument('--output', type=Path, required=True)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument('--simulated', '--fixture', action='store_true')
    kind.add_argument('--real', action='store_true')
    args = parser.parse_args(argv)
    for path in args.checkpoint:
        if args.output.resolve() in (path.resolve(), Path(str(path) + '.manifest.json').resolve()):
            parser.error('Output cannot be a checkpoint or sidecar')
    report = audit(args.checkpoint, directory=args.panel, simulated=args.simulated)
    raw = (json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('xb') as stream:
        stream.write(raw)
    print(f'{sha256(raw).hexdigest()}  {args.output}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
