"""Render AP10102 checked hard-val panel summaries to PNG, CSV and a hash manifest."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eval import chain_eval
from scripts import summarize_chain_val_panel as checker


def render(summary: dict, output_dir: Path) -> dict:
    if not isinstance(summary, dict) or summary.get('panel', {}).get('packet') != 'AP9403':
        raise ValueError('Expected AP10102 AP9403 summary')
    if summary.get('panel', {}).get('split') != 'val' or summary['panel'].get('questions') != 22:
        raise ValueError('Expected 22-row val panel')
    rows = summary.get('rows')
    if not isinstance(rows, list) or [r.get('config') for r in rows] != list(checker.CONFIGS):
        raise ValueError('Expected exactly C0, C1, C2 and C2-mix')
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=False)

    plot_rows = []
    verify_rows = []
    decisions = []
    for row in rows:
        n_verify = row['n_verify_known']
        dist = row.get('verify_loops_distribution') or {}
        if sum(dist.values()) != n_verify:
            raise ValueError(f"{row['config']}: verify telemetry count disagrees with distribution")
        verify_rows.append({'config': row['config'], 'verify_loops_distribution': dist})
        expected = row['expected']
        correct = row['correct']
        graded = row['graded']
        plotted_accuracy = correct / graded if graded else None
        eligible = (plotted_accuracy is not None and graded == expected
                    and row.get('panel_mean_cost_usd') is not None
                    and row.get('coverage_status') == 'complete')
        reason = None
        if not eligible:
            reasons = []
            if row.get('coverage_status') != 'complete': reasons.append('coverage incomplete')
            if graded < expected: reasons.append(f'insufficient grades ({graded}/{expected})')
            if plotted_accuracy is None: reasons.append('accuracy unavailable')
            if row.get('panel_mean_cost_usd') is None: reasons.append('full-panel cost unavailable')
            reason = '; '.join(reasons) or 'ineligible'
        else:
            plot_rows.append({'config': row['config'], 'accuracy': plotted_accuracy,
                              'mean_cost_usd': row['panel_mean_cost_usd']})
        decisions.append({'config': row['config'], 'eligible_accuracy_cost': eligible,
                          'excluded_reason': reason, 'coverage_status': row['coverage_status'],
                          'expected': row['expected'], 'observed': row['observed'],
                          'graded': row['graded'], 'cost_known': row['n_cost_known'],
                          'verify_known': n_verify, 'verify_missing': row['expected'] - n_verify})

    cost_summary = {'rows': plot_rows}
    simulation_label = 'SIMULATED' if summary['simulated'] else 'REAL'
    cost_info = chain_eval.plot_chain_accuracy_cost(
        cost_summary, output_dir / 'accuracy_vs_cost.png',
        title=f'Hard val AP9403, n=22, {simulation_label}: accuracy vs full-panel cost')
    cost_info['skipped_configs'] = [item['config'] for item in decisions if not item['eligible_accuracy_cost']]
    cost_info['excluded_reasons'] = {item['config']: item['excluded_reason'] for item in decisions
                                     if not item['eligible_accuracy_cost']}
    verify_info = chain_eval.plot_verify_rounds_histogram(
        {'rows': verify_rows}, output_dir / 'verify_rounds_histogram.png',
        configs=checker.CONFIGS,
        title=f'Hard val AP9403, n=22, {simulation_label}: Verify telemetry')

    csv_path = output_dir / 'panel_data.csv'
    fieldnames = list(rows[0].keys())
    with csv_path.open('x', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)
    decision_path = output_dir / 'plot_eligibility.json'
    decision_path.write_text(json.dumps(decisions, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')
    artifacts = {}
    for path in sorted(output_dir.iterdir()):
        if path.is_file() and path.name != 'manifest.json':
            artifacts[path.name] = {'sha256': sha256(path.read_bytes()).hexdigest(), 'bytes': path.stat().st_size}
    manifest = {'schema_version': 1, 'simulated': summary['simulated'], 'panel': summary['panel'],
                'checkpoints': summary['checkpoints'], 'expected_per_config': 22,
                'accuracy_denominator': 'correct / graded; plotted only when graded = 22',
                'cost_denominator': '22 panel questions; null unless all 22 have cost',
                'verify_denominator': 'known verify_loops observations; missing = 22 - known',
                'plot': {'accuracy_vs_cost': cost_info, 'verify_rounds_histogram': verify_info},
                'artifacts': artifacts}
    raw = json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + '\n'
    (output_dir / 'manifest.json').write_text(raw, encoding='utf-8')
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--panel', type=Path, default=checker.panel.PACKET)
    parser.add_argument('--checkpoint', action='append', type=Path, default=[])
    parser.add_argument('--output-dir', type=Path, required=True)
    kind = parser.add_mutually_exclusive_group(required=True)
    kind.add_argument('--simulated', action='store_true')
    kind.add_argument('--real', action='store_true')
    args = parser.parse_args(argv)
    summary = checker.summarize(args.checkpoint, directory=args.panel, simulated=args.simulated)
    render(summary, args.output_dir)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
