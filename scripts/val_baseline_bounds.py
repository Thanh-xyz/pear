"""Offline identification bounds for always-tier accuracy on assigned val only.

Observed accuracy conditions on reaching the tier. Bounds are not confidence
intervals: each missing outcome can be either wrong or correct, independently
of the outcomes at other tiers. No router or threshold is fitted here.
"""

from __future__ import annotations

import json
import sys
from hashlib import sha256
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if __name__ == '__main__':
    sys.path.insert(0, str(ROOT))

from scripts import cascade_val_panel as panel
from src.metrics import accuracy


OUTPUT = panel.EXPORT.parent.parent / 'val-baseline-bounds'
UNAVAILABLE = {
    'apgr': 'No router curve or fully observed strong endpoint on this panel.',
    'cpt': 'No router curve or fully observed strong endpoint on this panel.',
    'cost_usd': 'No complete always-tier usage and verified pricing in the panel.',
    'max_savings': 'No identified reference and counterfactual costs.',
}


def baseline_bounds(assigned: pd.DataFrame) -> list[dict]:
    """Summarize AP9401 nullable correctness, never inferring it from labels."""
    n = len(assigned)
    if not n:
        raise ValueError('Empty assigned validation panel')
    if assigned['id'].isna().any() or not assigned['id'].is_unique:
        raise ValueError('Missing or duplicate panel id')
    if not (assigned['split'].isin(['val']).all() and assigned['status'].isin(['assigned']).all()):
        raise ValueError('Expected assigned val rows only')

    rows = []
    for index, tier in enumerate(panel.TIERS):
        outcomes = assigned[f'correct_{tier}']
        if (outcomes.notna() & assigned['skipped'].map(lambda tiers: tier in tiers)).any():
            raise ValueError('Skipped tier has a correctness value')
        observed_accuracy = accuracy(outcomes)  # validates booleans, excludes nulls
        observed = int(outcomes.count())
        correct = int(outcomes.dropna().sum())
        missing = n - observed
        rows.append({
            'baseline': f'B{index}', 'tier': tier, 'panel_n': n,
            'observed_correct': correct, 'observed_wrong': observed - correct,
            'unobserved': missing, 'observed_n': observed,
            'observed_accuracy': observed_accuracy,
            'lower_bound': correct / n, 'upper_bound': (correct + missing) / n,
            'panel_accuracy': None if missing else observed_accuracy,
            'panel_accuracy_reason': 'unobserved_counterfactuals' if missing else None,
            **dict.fromkeys(UNAVAILABLE),
        })
    return rows


def _digest(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def write_audit(output: Path = OUTPUT) -> None:
    assigned, excluded = panel.load_cascade_val_panel()
    rows = baseline_bounds(assigned)
    counts = [(row['observed_n'], row['observed_correct']) for row in rows]
    if counts != [(475, 219), (256, 234), (22, 12)]:
        raise ValueError('Unexpected always-tier counts for pinned snapshot')

    sources = [panel.EXPORT, panel.PLAN, panel.DATASET, Path(panel.__file__).resolve(),
               Path(__file__).resolve(), ROOT / 'src/metrics.py']
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / 'baseline_bounds.csv'
    pd.DataFrame(rows).to_csv(csv_path, index=False, na_rep='null', lineterminator='\n')
    manifest = {
        'scope': 'Offline assigned val diagnostic only; not an official benchmark.',
        'assigned_val': len(assigned), 'excluded_val': len(excluded),
        'excluded_by_status': excluded['status'].value_counts().to_dict(),
        'test_rows_analyzed': 0,
        'observed_accuracy': 'correct / observed_n, conditional on reaching the tier; null if none.',
        'panel_accuracy': 'Only identified when all N assigned val outcomes are observed.',
        'bounds': ('Missingness identification bounds [correct/N, (correct+unobserved)/N]; '
                   'not confidence intervals. No monotonicity or imputation.'),
        'unavailable': {key: {'value': None, 'reason': reason} for key, reason in UNAVAILABLE.items()},
        'sources_sha256': {str(p.relative_to(ROOT)): _digest(p) for p in sources},
        'baseline_bounds.csv_sha256': _digest(csv_path),
    }
    (output / 'manifest.json').write_text(
        json.dumps(manifest, indent=2, sort_keys=True, allow_nan=False) + '\n', encoding='utf-8')


if __name__ == '__main__':
    write_audit()
