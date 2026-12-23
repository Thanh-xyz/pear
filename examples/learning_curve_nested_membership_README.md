# AP349 — nested membership design control (offline)

Run from the repository root:

```bash
.venv/bin/python -m examples.learning_curve_nested_membership_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP349/replay
.venv/bin/python -m pytest tests/test_learning_curve_nested_membership_offline.py
```

Synthetic / `not_reviewed` only; no API, credentials, project labels or production
learning-curve changes. Existing reference examples and `eval/ablation.py` remain
unchanged. Both schedules select whole groups: 2/5/10/20 groups (16/40/80/160
rows), corresponding to 10/25/50/100%, evaluated on the same 48 rows in 6 disjoint
groups. Evaluation IDs, groups and normalized questions do not overlap training.

Nested sampling takes prefixes of one seeded permutation. Independent sampling
uses separate SeedSequence child streams for each level; independence does not
guarantee a dropped group, so the locked fixture explicitly tests the witness.
The adversarial fixture predeclares that the first five nested groups and the
first two independent groups follow the evaluation rule; all other groups
reverse it. The groups dropped from the first independent subset at 25% have
all three toy coordinates multiplied by a locked factor of eight (recorded as
`coordinate_scale`); all other training and evaluation rows retain scale one.
Their aligned, high-leverage signal changes the separately fitted union's
ranking; removing those groups leaves the next subset's reversed signal.
Equal-sized groups with unit-scale coordinates had identical union/next AUCs
and did not establish the required composition witness. No estimator setting,
metric threshold, seed, row count or evaluation target is changed by this control.
This is an intentionally
constructed design counterexample, not an estimate of real source frequencies.
Neither seeds nor regimes are chosen by an evaluation-score search.

Every subset gets newly fitted StandardScaler + LogisticRegression heads (three
binary correctness targets, not routing labels), random_state=42, C=1,
solver=lbfgs, max_iter=1000. The existing default evaluator provides AUC per tier
and APGR on the fixed threshold grid. The report captures full estimator/scaler
parameters, fit arrays, coefficients, predictions, input hashes and membership.
Costs are illustrative units; API usage and billed USD remain null.

For each independent transition A→B, separately fit U=A∪B. Then, for each metric,
`score(B)-score(A) = [score(U)-score(A)] + [score(B)-score(U)]`.
The first term adds data without removing A; the second removes A\B while keeping
B fixed. A nonzero second term is a concrete composition witness: interpreting
the observed delta as *only* added data is invalid. This pathwise decomposition
is not a population causal attribution or a claim about which group is harmful.
The last transition has no removals and serves as a zero-removal sanity control.

`replay.json` contains the fixture, full membership manifests, pairwise retained /
added / dropped IDs and groups with counts, metrics and witnesses. Three CSVs
provide metrics, transitions and witnesses. There are 8 curve fits plus 3 union
control fits = 11 router fits / 33 binary estimator fits. Equality at 100% is
expected because both schedules end with the identical full training pool.

This closes only the **offline design control** for week07 train-size ablation.
It does not train a real router, establish monotonic nested curves, demonstrate
sufficient labels, or complete the real-data AUC/APGR/label-budget experiment.
