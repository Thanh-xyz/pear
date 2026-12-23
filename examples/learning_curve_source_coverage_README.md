# AP542 — source coverage within a nested learning curve

Run entirely offline from the repository root:

```bash
.venv/bin/python -m examples.learning_curve_source_coverage_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP542
.venv/bin/python -m pytest tests/test_learning_curve_source_coverage_offline.py -q
```

The unchanged `run_train_size_ablation` selects 10/25/50/100% **groups**, rounded
up. A lightweight sklearn logistic regression is actually fitted each time;
only the numeric toy feature enters the model, not source, ID, group or split.
Both branches use the same 45 evaluation rows (three source panels with all
three classes), with disjoint train/evaluation IDs, groups and question content.

The 12-group, 234-row fixture reuses AP505 observations. Synthetic source tags
are deliberately assigned along seed 42's group order to exhibit discovery:
2/3/6/12 groups expose 1/1/2/3 sources. This is fixture engineering to ensure a
coverage witness, not seed selection on evaluation scores. Other sampling seeds
remain reproducible but need not show this exact schedule.

The `same_source_growth` branch restricts training to source A's three groups.
Its 1/1/2/3 group schedule explicitly includes a rounding plateau, followed by
growth without any additional source. It uses the same evaluation panel, not a
source-filtered or changing denominator. Budgets differ between branches;
there is no matched-budget causal claim.

`replay.json` records full fixture, hashes, actual fit ID/group/source manifests,
learned coefficients, predictions, panel IDs and group/row budgets per fit.
`source_coverage.csv` retains all three sources at every fraction in each branch
(24 rows), including sources with zero training exposure. Accuracy means correct
predictions divided by that source's fixed evaluation row count. Zero exposure
is a measured count, not unknown usage. Provider billing and tokens remain null.
Repeated fits reuse labels; do not sum their row counts as distinct labels.

This completes an offline diagnostic associated with week07:24 and informs
week07:28, **not** project learning-curve acceptance or LOSO. A single curve
cannot causally disentangle extra labels from source composition. The source
tags here do not encode real distribution shift; scores are synthetic, not
generalization evidence. Real source-balanced, matched-budget repeated runs and
the separate LOSO protocol are still required. No sampler, threshold, routing
label definition, real split, API or label collection is modified.
