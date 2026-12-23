# AP315 — class prevalence, fixed feature-variant scores (offline)

Run from the repository root:

```bash
.venv/bin/python examples/ablation_class_prevalence_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP315
.venv/bin/python -m pytest tests/test_ablation_class_prevalence_offline.py -q
```

This is a synthetic metric diagnostic, **not test results**, training, feature
selection, or evidence that manual features improve a model. Eight original string
IDs have two hypothetical, fixed score columns (`embedding_only`,
`embedding_manual`). Both variants use the exact same IDs and weights. No estimator
is loaded or fitted and no winner is chosen. Scores, threshold `score >= 0.5`, and
prevalences (0.2, 0.5, 0.8) are constants set before metrics are calculated.
No official split, threshold, routing label, or model tier changes.

For original size n and class counts n1, n0, each positive receives weight n*p/n1
and each negative n*(1-p)/n0. Total weight stays n; normalized weights within each
class remain uniform. Hence **the full empirical conditional score distributions
stay unchanged**, not just their means. Output separates original ID counts,
per-ID weights, effective class weights, and total effective weight. These weights
are mass, not new independent observations or an effective statistical sample size.

Every scenario reports ROC-AUC, **average precision**, accuracy, positive-class
precision/recall, FPR, weighted TP/FP/TN/FN, and the always-majority accuracy
baseline `max(p, 1-p)` (class 0 breaks a 50:50 tie). Average precision is sklearn's
step-integrated precision-recall metric, **not APGR** and not trapezoidal PR-AUC.
It does not replace the project's required APGR metric.

ROC-AUC is P(score_positive > score_negative) plus half the tie probability.
It is invariant here because only class prior mass changes. Precision is
`TPR*p / (TPR*p + FPR*(1-p))`; average precision also depends on prevalence.
Accuracy is `TPR*p + (1-FPR)*(1-p)`. Do not generalize ROC-AUC invariance to arbitrary
dataset shifts: changing conditional score distributions can change ROC-AUC.
Outputs reconstruct precision from the rates independently of weighted confusion;
tests also compare weighted rank metrics against uniform within-class replication.

Single effective class makes ROC-AUC null with a reason. No positive mass makes
average precision and recall null (explicit convention rather than sklearn's
warning/zero). No predicted-positive mass makes precision null with a reason.
All-positive average precision is 1; FPR is null when negative mass is absent.
Invalid/missing scores are rejected, not treated as wrong predictions. Reweighting
requires both original classes and cannot invent an absent conditional law.
API usage and price are unknown/null, not claims of measured API usage or cost.

## Relation to week07 and earlier diagnostics

This provides offline metric interpretation evidence for
[week07 lines 24–25](../docs/templates/weeks/week07.md#L24-L25) (learning-curve
AUC/APGR and feature ablation), not completion of either real-data requirement.
Real ablation acceptance remains class B. Unlike AP299/AP304's
[source-stratified AUC](source_stratified_auc_offline.py), this example changes
only class prevalence while preserving conditional scores; there is no source
mix perturbation or within/between-source decomposition. Unlike AP210/AP285's
[group weighting](ablation_group_weighting_offline.py), weights are by target
class, not question group. Unlike AP298/AP303's
[winner optimism](ablation_winner_optimism_offline.py), there is no selection step.
