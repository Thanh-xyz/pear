# Synthetic grouped calibration optimism — AP348

Offline diagnostic only: no real val/test, API, model inference, routing label or
threshold changes. Reuses `src.routers.threshold.fit_tier_calibrator` (isotonic)
and `eval.plots.compute_reliability_bins`, without production edits.

```bash
.venv/bin/python -m examples.calibration_crossfit_optimism_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP348
.venv/bin/python -m pytest tests/test_calibration_crossfit_optimism_offline.py
```

## Locked design

Seed 348; 64 synthetic groups, three distinct row IDs per group. Frozen uniform
scores in [.05,.95] and independent Bernoulli(.5) group outcomes deliberately
contain no predictive signal. Replicates share both score and label; group, not
row, is the independent unit. The first 24 groups (72 rows) form calibration;
40 groups (120 rows) are confirmation. A seed-fixed group permutation assigns
the calibration groups to four folds of six groups. These choices, isotonic,
and eight uniform [0,1] bins are fixed, not swept or selected using confirmation.
IDs and group IDs have separate namespaces; all data are `not_reviewed`.

For each fold, fit only the other 18 calibration groups and predict the held-out
six. Reconcile exact OOF coverage and empty fit/evaluation group intersections.
Persist ordered fit/evaluation IDs, groups, fit hashes and actual learned
isotonic thresholds. Fit a separate final calibrator on all calibration rows;
use this same final calibrator for the in-sample and locked confirmation rows.
Confirmation labels never enter a fit. A negative control inverts them and
checks that every learned parameter and prediction is unchanged.

## Interpretation and evidence

`summary.csv` compares Brier, ECE and row/group counts for in-sample, pooled OOF,
and confirmation. `bins.csv` provides reliability-diagram coordinates and
counts with identical edges, including empty bins. `predictions.csv` supports
ID-level reconciliation; `manifest.json` includes the complete synthetic
fixture and canonical sorted compact JSON SHA-256. `results.json` contains all
tables. Repeated exports are byte-identical in the same dependency environment.

The locked fixture illustrates optimistic resubstitution: in-sample isotonic
ECE is essentially zero, while OOF/confirmation ECE and Brier are larger. Tests
assert this fixture-specific counterexample, NOT that calibration always helps,
that OOF must equal confirmation, or that any particular method is superior.
OOF evaluates a *procedure* trained on 18 groups; it is not the prediction of
one deployable model trained on 24. The final all-calibration model is what
could be deployed after a separate real-data protocol, not an ensemble chosen
using confirmation. Confirmation measures that final model on held-out groups.
Pooled ECE is nonlinear and bin-dependent, not a mean of fold ECEs. No confidence
intervals, method selection, real-data quality or deployment claims follow
from this small clustered synthetic example. Equal group sizes make row and
group weighting agree here; do not assume that for real data.

This supplies offline methodological evidence for week04 calibration/reliability
and week07 reporting, not closure of real-data calibration/policy selection.
