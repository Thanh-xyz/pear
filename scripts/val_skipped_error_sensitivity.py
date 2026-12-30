"""Offline sensitivity of AP9602 assigned-val bounds to a per-router skipped error cap."""

from __future__ import annotations

import argparse
import hashlib
import json
from io import BytesIO
from numbers import Integral
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'report/results/val-router-20261226'
OUTPUT = ROOT / 'data/processed/audits/2026-12-26/val-skipped-error-sensitivity'
CSV_NAME = 'skipped_error_sensitivity.csv'
INPUT_SHA256 = {
    'manifest.json': '712f82d085bf54bc7bf8efc1c70564a1be731c867a2b67d5fa27f21c4789521f',
    'router_bounds.csv': '1bbc7c1ab3aed00389ed3c6f5dd74df68554d4a2d8f4e393f64ed4531dde937a',
}
Q_PERCENT = (0, 5, 10, 25, 50, 100)
N = 475


def scenario(observed_correct: int, observed_n: int, skipped_n: int, q_pct: int) -> dict:
    """At most q_pct percent wrong among this router's selected skipped slots."""
    values = (observed_correct, observed_n, skipped_n, q_pct)
    if any(isinstance(x, bool) or not isinstance(x, Integral) for x in values):
        raise ValueError('Counts and percentage must be integers')
    correct, observed, skipped, pct = map(int, values)
    if not 0 <= pct <= 100:
        raise ValueError('q_pct outside [0, 100]')
    if not 0 <= correct <= observed or skipped < 0 or observed + skipped != N:
        raise ValueError('Inconsistent counts for assigned validation')
    max_errors = pct * skipped // 100
    upper = correct + skipped
    lower = upper - max_errors
    return {
        'q_pct': pct, 'assigned_n': N, 'observed_correct': correct, 'observed_n': observed,
        'skipped_n': skipped, 'max_skipped_errors': max_errors,
        'lower_correct': lower, 'upper_correct': upper,
        'lower_bound': lower / N, 'upper_bound': upper / N,
    }


def sensitivity(bounds: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for row in bounds.itertuples(index=False):
        if row.assigned_n != N:
            raise ValueError('Expected 475 assigned validation IDs')
        for pct in Q_PERCENT:
            result = scenario(row.observed_correct, row.observed_n, row.skipped_n, pct)
            if (result['upper_bound'] != row.upper_bound or
                    (pct == 100 and result['lower_bound'] != row.lower_bound)):
                raise ValueError(f'Inconsistent AP9602 endpoints: {row.router}')
            rows.append({'router': row.router, **result})
    return pd.DataFrame(rows)


def load_inputs() -> tuple[pd.DataFrame, dict]:
    inputs = {}
    for name, expected in INPUT_SHA256.items():
        data = (SOURCE / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f'Unexpected SHA-256: {name}')
        inputs[name] = data
    ref = json.loads(inputs['manifest.json'])
    bounds = pd.read_csv(BytesIO(inputs['router_bounds.csv']), float_precision='round_trip')
    if (len(bounds) != 5 or not bounds.router.is_unique or bounds.router.tolist() != ref['routers']
            or ref['val_assigned'] != N or ref['val_excluded'] != 18 or ref['test_evaluated'] != 0):
        raise ValueError('Unexpected router or validation scope')
    return bounds, ref


def run(output: Path = OUTPUT) -> None:
    bounds, ref = load_inputs()
    table = sensitivity(bounds)
    data = table.to_csv(index=False, lineterminator='\n').encode('utf-8')
    script = Path(__file__).resolve()
    manifest = {
        'task_id': 'AP9983', 'source_task': 'AP9602', 'mode': ref['mode'],
        'routers': ref['routers'], 'diagnostic_threshold': ref['diagnostic_threshold'],
        'val_n': ref['val_n'], 'val_assigned': N, 'val_excluded': ref['val_excluded'],
        'excluded_status': ref['excluded_status'], 'test_evaluated': 0,
        'rows': len(table), 'q_pct': Q_PERCENT, 'selection_or_lock': False,
        'warning': 'q is a hypothetical scenario, not measured or estimated. No ID-level imputation. '
                   'Assigned and full validation point accuracies remain unknown.',
        'scope': 'Separate cap per router on its selected skipped slots. A pooled panel cap does '
                 'not imply these caps. Slots may overlap; no independence, paired bounds or ranking.',
        'bounds': 'U = observed_correct + skipped_n; L = U - floor(q_pct * skipped_n / 100). '
                  'Divide by assigned_n. U is unchanged; any tightening of L is conditional. '
                  '100% recovers AP9602; 0% assumes all selected skipped slots correct.',
        'source_review': ref['review'],
        'input_sha256': {str((SOURCE / name).relative_to(ROOT)): digest
                         for name, digest in INPUT_SHA256.items()},
        'script_sha256': hashlib.sha256(script.read_bytes()).hexdigest(),
        'output_sha256': {CSV_NAME: hashlib.sha256(data).hexdigest()},
    }
    output.mkdir(parents=True, exist_ok=False)
    (output / CSV_NAME).write_bytes(data)
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()
