# SYNTHETIC: cascade observation bias after preserving missingness

Run offline from the repository root:

```bash
.venv/bin/python -m examples.calibration_cascade_observation_bias_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP526
.venv/bin/python -m pytest tests/test_calibration_cascade_observation_bias_offline.py -q
```

## What is checked mathematically

Eight literal synthetic questions have complete independent per-tier probabilities
of correctness and binary outcomes. These probabilities are not route-class
probabilities and need not sum to one. The oracle is kept separately from a
nullable observation view. Local is always observed; Flash is observed iff Local
is incorrect; Pro iff both Local and Flash are incorrect. This simulates collection
with correctness checking, not knowledge available to an inference-time router.

For tier t, the two finite-fixture estimands are:

- `oracle_all_brier`: mean of `(p_t - y_t)^2` over all eight questions.
- `observed_only_brier`: mean of the same loss conditional on `O_t = 1`.

Reliability compares mean predicted probability with empirical correctness in
each fixed bin, either over all questions or conditional on observation. ECE is
the absolute reliability gap weighted by the respective scope's bin counts.
Both scopes reuse `eval.plots.compute_reliability_bins` with four identical bins;
there is no calibration fit, threshold tuning, reweighting or label inference.

| tier | total / observed / unobserved | observation rate | oracle Brier | conditional Brier | oracle ECE | conditional ECE |
|---|---|---|---|---|---|---|
| local | 8 / 8 / 0 | 1 | .25 | .25 | 0 | 0 |
| flash | 8 / 4 / 4 | .5 | .1875 | .3125 | 0 | .25 |
| pro | 8 / 2 / 6 | .25 | .109375 | .390625 | 0 | .375 |

Skipped scores and correctness stay missing (`null` in CSV), never false/zero.
The conditional denominator is the observed count, not eight. All tiers are
empirically calibrated in the complete oracle fixture but not necessarily in the
selected subset. A Brier difference alone is not a proof of miscalibration:
Brier also depends on outcome composition; the reliability bins/ECE supply the
separate calibration witness here. Complete-observation controls make both
scopes identical; row permutation preserves summary, bins and fixture hash.

## Artifacts and limits for real data

`summary.csv` is a pandas per-tier comparison with total/observed/unobserved
counts, observation rate, Brier/ECE/MCE and valid/skipped counts for each scope.
`bins.csv` supplies the two reliability tables; `observed_slots.csv` exposes the
missing-preserving view; `full_observation_control.csv` gives the control.
`manifest.json` marks the fixture synthetic and records its deterministic hash.
Tests block network calls and check both controls and exact metric witnesses.

The complete table is **only a synthetic oracle**. Real cascade labels do not
contain correctness for skipped tiers. Preserving missingness prevents invented
errors, but does not make observation independent of outcomes or make those
unobserved labels identifiable. Conditional calibration must not be published
as calibration of the entire validation set. Deterministic cascade selection
also leaves some observation propensities zero; this example does not propose
an unsupported inverse-probability correction. A justified full-observation
audit design would be a separate, explicitly approved data collection task.

No exports, real labels, APIs, PhoBERT inference, live pricing, split changes or
fitted calibration are involved. Usage/cost remain unknown (`null`). This closes
only an offline interpretation witness, not week04 real calibration acceptance.
