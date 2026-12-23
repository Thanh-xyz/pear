# AP515 — SYNTHETIC per-tier calibration

Run from the repository root:

```bash
.venv/bin/python -m examples.phobert_per_tier_calibration_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP515/cli
.venv/bin/python -m pytest tests/test_phobert_per_tier_calibration_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/phobert_per_tier_calibration_offline.ipynb
```

The notebook imports the harness; all Brier, ECE and reliability-bin calculations
use `eval.plots.compute_reliability_bins` unchanged. No model loading, inference,
labels on disk, calibration fitting, threshold search or network access is needed.
These literal scores stand for the independent correctness heads described by
`src/routers/base.py`, not a three-class distribution. Their row sum is 0.75;
there is deliberately no normalization or averaging of heads within a question.

## Fixed counterexample and hand references

Eight complete questions have score 1/4 in every head. Correct outcomes are
0/8 (local), 4/8 (flash), 2/8 (pro). A ninth question has a missing outcome,
a missing score, and both missing respectively. Missing pairs are excluded,
never assigned outcome zero. Missing-score/outcome counts overlap and must not
be added; `n_skipped` counts the union. Empty-bin metrics are null, not zero.

With four equal-width bins fixed in advance, all valid scores fall in [0.25,0.5).
Per-head signed observed-minus-predicted gaps are -1/4, +1/4, 0. ECE is therefore
1/4, 1/4, 0. Brier is 1/16, 5/16, 3/16 respectively. Balanced pooling has
6/24 correct, ECE 0 and Brier 3/16: pooling hides opposing head biases.
Brier is a proper prediction score, not a pure measure of calibration error.
Zero empirical ECE on this fixture does not certify population calibration.

## Composition control and units

The second scenario repeats **every** local record three times, holding flash
and pro fixed. No score or outcome in any tier changes, and per-tier metrics
are invariant. Pooled valid counts become 24+8+8=40, success fraction 6/40,
ECE |6/40-1/4|=1/10, Brier 11/80. This is an explicit multiplicity-weighted
composition counterfactual, not 40 independent questions or new evidence.
The corresponding total/missing counts are 45/5 (baseline 27/3), and unique
question count remains nine. Tables and figure label the sample unit as
question–tier copies; Brier/ECE and axes use dimensionless fractions [0,1].
No uncertainty intervals are estimated; correlated heads and repeated copies
must not be treated as independent observations for inference.

Fixture hash uses compact sorted-key UTF-8 JSON sorted by question/tier, including
nulls. Seed is null because no random generator is used. Default review status
is `not_reviewed`. Outputs are SYNTHETIC method checks only: no claim about
real PhoBERT quality, CPU inference, fitted calibration or router comparison.
The week04 real calibration checklist must remain open.
