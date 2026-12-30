"""Compare AP10102-checked val checkpoints offline, without regrading or ranking configs."""
from __future__ import annotations

import argparse
from itertools import combinations
import json
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval.chain_comparison import compare_chain_logs
from scripts import summarize_chain_val_panel as adapter


def _coverage(ids, left, right, stats):
    # AP10102 permits at most one record per (config, ID). Two records can
    # still be unpairable: absent mode is not a wildcard for an explicit mode.
    a, b = ids.intersection(left), ids.intersection(right)
    both = len(a & b)
    return {
        'expected': len(ids), 'n_both_checkpoints': both,
        'n_missing': len(ids) - both,
        'n_left_only': len(a - b), 'n_right_only': len(b - a),
        'n_neither': len(ids - a - b),
        'n_mode_mismatch': both - stats['n_matched'],
        'grade_coverage': stats['n_pair_graded'] / len(ids),
    }


def compare(checkpoints, *, simulated: bool, directory=adapter.panel.PACKET):
    info, labels, groups, fps, modes, sources, bound = adapter.load_checkpoints(
        checkpoints, simulated=simulated, directory=directory)
    ids = set(labels)
    hard = {qid for qid in ids if labels[qid] == 3}
    rows, label3 = [], []
    for left, right in combinations(adapter.CONFIGS, 2):
        a, b = groups[left], groups[right]
        result = compare_chain_logs([*a.values(), *b.values()], left_config=left, right_config=right)
        # The evaluator's left_only/right_only count unmatched identity keys,
        # whereas panel coverage counts missing IDs independently of mode.
        stats = {key: result[key] for key in (
            'left_config', 'right_config', 'n_matched', 'n_pair_graded', 'n_error', 'n_unknown',
            'both_correct', 'left_only_correct', 'right_only_correct', 'both_wrong',
            'left_accuracy', 'right_accuracy', 'delta_accuracy', 'telemetry',
        )}
        rows.append({**stats, **_coverage(ids, a, b, stats)})
        if left == 'C0':
            subset = result['label3']
            label3.append({
                'left_config': left, 'right_config': right,
                **subset, **_coverage(hard, a, b, subset),
                'incremental_right_rescue_rate_expected': subset['incremental_right_rescues'] / len(hard),
                'lost_left_rescue_rate_expected': subset['lost_left_rescues'] / len(hard),
            })

    return {
        'simulated': simulated, 'panel': info, 'checkpoints': sources,
        'configs': [{
            'config': cfg, 'manifest_sha256': fps.get(cfg), 'tutor_mode': modes.get(cfg),
            'scope_binding': ('no_records' if not groups[cfg] else 'sidecar' if fps[cfg] in bound
                              else 'fingerprint_only'),
        } for cfg in adapter.CONFIGS],
        'definitions': {
            **result['definitions'],
            'scope_binding': 'fingerprint_only does not verify question/gold identity against the panel',
            'n_missing': 'n_left_only + n_right_only + n_neither by ID, ignoring mode',
            'expected': 'n_missing + n_mode_mismatch + n_matched; 22 val IDs or 10 for label 3',
            'grade_coverage': 'n_pair_graded / expected; only these pairs enter the four outcome cells',
            'label3': ('C0 left; incremental_right_rescues = wrong to correct; lost_left_rescues = '
                       'correct to wrong. Rates suffixed _expected count confirmed changes / 10; '
                       'accuracy uses only jointly graded label-3 pairs.'),
        },
        'rows': rows, 'label3_vs_c0': label3,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', type=Path, default=adapter.panel.PACKET)
    parser.add_argument('--checkpoint', action='append', type=Path, default=[], help='Repeat for shards')
    parser.add_argument('--output', type=Path, required=True, help='New JSON file only')
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument('--simulated', action='store_true', help='Synthetic fixture outcomes')
    kind.add_argument('--real', action='store_true', help='Caller declares existing non-simulated logs')
    args = parser.parse_args(argv)
    for path in args.checkpoint:
        if args.output.resolve() in (path.resolve(), Path(str(path) + '.manifest.json').resolve()):
            parser.error('Output cannot be a checkpoint or sidecar')
    result = compare(args.checkpoint, directory=args.panel, simulated=args.simulated)
    raw = json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2) + '\n'
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8') as stream:
        stream.write(raw)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
