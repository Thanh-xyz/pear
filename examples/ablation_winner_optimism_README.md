# AP298 — winner optimism, synthetic-only

Run from the repository root (no API, keys, downloads or real split access):

```bash
.venv/bin/python examples/ablation_winner_optimism_offline.py --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP298
.venv/bin/python -m pytest tests/test_ablation_winner_optimism_offline.py
```

The locked fixture has 120 train, 13 selection and 13 evaluation observations,
with pairwise-disjoint IDs, groups and NFC/whitespace-normalized content. Groups
are membership guards, not a claim of independent sampling units. Features and
noisy binary synthetic targets are drawn with data seed 298. These targets are
**not** the project's routing labels. Four real decision-tree feature/depth
variants use fixed fit seed 17; ties resolve to the first locked variant.

`eval.ablation.run_feature_ablation` fits each variant **once**, on train only,
and obtains aligned predictions on concatenated selection/evaluation features
with their gold column removed. All models finish fitting before either selector
runs. The valid selector receives only selection scores; the intentionally invalid
`negative_control` receives evaluation scores. The later reporting step attaches
both metrics to each winner; attaching an evaluation metric does not mean the
valid selector accessed it. Selection includes labels/scores, never model fitting.

The ledger contains each selector's accessed split, IDs and scores, winners,
selection/evaluation accuracies, aligned predictions with SHA-256, actual fit
IDs/input hashes, and serialized fitted-state hashes before/after selection.
The JSON also stores the complete synthetic fixture, seeds, locked variants,
shared API table and fixture hash. `manifest.json` hashes the result bytes.
Hashes support local reproducibility; serialized sklearn state hashes need not
match across Python/sklearn versions.

`apparent_evaluation_advantage` compares evaluation accuracy of the evaluation-
selected winner with that of the selection-selected winner. It is mechanically
nonnegative (possibly zero), **not** an unbiased estimate of population optimism.
Evaluation-selected performance is contaminated evidence, not independent
confirmation. One simulation cannot estimate a universal bias, confidence
interval, or real-world feature utility. Tests additionally construct relabeling
witnesses from two disagreeing prediction vectors: evaluation labels can flip
the negative-control winner without changing the valid winner, predictions or
fitted state. Those deliberately constructed witnesses are not empirical data.

Unlike AP216, which studies variation over training seeds, AP298 holds the fit
seed fixed and changes only which post-fit score table is used to select a
winner. The variation is selection reuse, not stochastic refitting. No real
val/test split, router, evaluator, threshold or deployment policy is changed.
Network entry points are blocked during the harness; usage/cost remain unknown
(`null`), not a provider pricing claim. This closes only an offline protocol
demonstration, not week-7 real-data ablation or independent review.
