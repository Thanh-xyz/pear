# AP458 — fixed-router, true-label mixture control (offline)

This supplements `docs/templates/weeks/week07.md:13–17`: confusion axes remain
**predicted tier (rows) × true label (columns)**. It does not close the real-test
matrix or manual-review checklist. All cases are synthetic and `not_reviewed`.
No model, network, threshold selection, fitting, or gold changes are involved.

## Locked design and denominators

The base per-label predicted-tier counts are `(8,1,1)`, `(2,6,2)`, `(4,3,3)`.
A multiplies these by `(7,2,1)` and B by `(1,2,7)`: both have 100 valid solvable
pairs but class prevalences `(70%,20%,10%)` and `(10%,20%,70%)`. Conditional
router behavior is identical, exactly, without sampling error. The documented
seed is 458; construction is deterministic enumeration, not random sampling.
Each set also contains five label-3 pairs and two separate incomplete rows.

For counts C[p,y], column normalization is P(p|y)=C[p,y]/sum_p C[p,y].
This is **not** row-normalized precision P(y|p), nor joint probability C/N.
Label 3 is displayed as its own column, never interpreted as an ordered fourth
routing tier. Existing production rates retain their denominator of all valid
pairs (including label 3); missing pairs remain excluded, never mapped to 3.
The supplementary pooled-solvable denominator excludes label 3. Both are shown.

Reference weights are locked **before analysis** at 1/3 for labels 0/1/2 only.
For route r, standardization is sum_y w[y] P(r|y); equal weighting is the
solvable-class macro, not a macro over label 3. If any positive-reference class
has zero valid pairs, its conditional probabilities and every standardized
rate are null (shown as NaN/undefined in pandas), not zero. No renormalization.

A versus B pooled-solvable exact/under/over is `(.71,.11,.18)` versus
`(.41,.53,.06)`, while standardized rates stay `(17/30,.30,2/15)`.
The B_changed intervention moves label-1 counts from `(2,6,2)` to `(2,5,3)`:
standardized exact drops to `16/30`, over rises to `1/6`, under stays `.30`.
Thus normalization removes label mix, not genuine within-class changes.
Under- and over-routing are distinct directional events, not interchangeable
costs; no empirical monetary or accuracy impact is inferred from route labels.

Unlike AP195/AP274 (source-mixture sensitivity), this changes only true-label
prevalence with one fixed synthetic source. Unlike AP320/AP410 (label-3 versus
missing denominators), label-3 and incomplete-row counts are held fixed; those
distinctions are preserved rather than being the experimental intervention.

## Reproduce

From repository root:

```sh
.venv/bin/python -m examples.route_class_mix_control_offline
.venv/bin/python -m pytest tests/test_route_class_mix_control_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/route_class_mix_control.ipynb --inplace
.venv/bin/python -m pytest tests/test_route_class_mix_control_notebook.py -q
```

The notebook imports shared example logic, which delegates confusion and route
classification/rates to unchanged `eval.error_analysis` APIs. Saved JSON
contains per-population input SHA-256, counts, conditional probabilities,
denominators, fixed reference, and rates (not the full row dataset). Notebook
tests reconcile saved numerical output with fresh example computation and
independent closed-form expectations, and check rendered image outputs.
