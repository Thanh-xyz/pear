# AP518 — frozen-score evaluation panel control

This synthetic **design control is not a real model learning curve**. Fractions
10/25/50/100% are nominal labels: no router is trained. No project data, held-out
labels, API, threshold tuning, split creation or gold modifications are involved.

The helper defines one immutable score per synthetic ID. Every changing panel has
8 rows, 4 groups and balanced classes (4 positive, 4 negative). Its ROC AUC rises
from **0.125 → 0.25 → 0.75 → 0.875**, entirely because its membership changes.
The four-ID intersection (2 groups, 2 positive, 2 negative) yields **0.5 at every
level**. This is a deliberately constructed counterexample, not a prevalence or
training-size effect. No APGR estimate or claim about sufficient labels is made.

`analyze_panels` aligns by ID, rejects duplicate IDs in the fixture and any panel,
and reports unknown IDs as errors. An empty or single-class panel yields JSON
`null`, status `undefined`, and reason `empty_panel` or `single_class`. It never
replaces an undefined AUC with 0 or 0.5. The manifests expose ID/group membership,
membership and score hashes, class counts and sample denominators. Hashes sort by
ID and do not change under input row order or panel order. Review remains
`not_reviewed`. The fixture is deterministic without RNG (seed `null`).

Run from the repository root:

```bash
.venv/bin/python -m examples.learning_curve_eval_panel_control_offline --output-dir data/processed/audits/AP518
.venv/bin/python -m pytest tests/test_learning_curve_eval_panel_control_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/learning_curve_eval_panel_control_offline.ipynb
```

The notebook imports the helper rather than duplicating evaluation rules. ROC
AUC uses sklearn's established `roc_auc_score`, also used by `eval.ablation`;
the general ablation evaluator is not modified. For an actual learning curve,
retain train membership/seed controls, evaluate each fitted predictor on the
same predeclared panel, and report panel coverage. An intersection may be small,
unrepresentative or undefined; do not treat it as evidence of real-model quality.
