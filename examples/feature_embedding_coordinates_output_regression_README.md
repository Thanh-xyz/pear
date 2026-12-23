# AP632 — coordinate-control output regression (offline)

Run from the repository root:

```sh
.venv/bin/python -m pytest tests/test_feature_embedding_coordinates_output_regression.py tests/test_feature_embedding_coordinates_notebook.py -q
git diff --check
```

The new test parses **saved and fresh-kernel HTML**, including pandas MultiIndex
rowspans. It locks provenance (24 train / 12 eval, 18 fits), all 216 paired
condition × variant × ID records, nine coordinate-metric rows, six preprocessing
rows and nine row-order checks with 12 paired IDs each. Pair checks use keys,
not the incoming row order. The existing preview deliberately uses `head(12)`:
it displays `embedding_manual` × 12 IDs, not all 36 variant/ID combinations;
the full 216-record check covers all three variants separately.

Original and synchronized train/eval coordinate swaps **with refit** retain toy
parity predictions. Eval-only swaps retain the original head and invert those
predictions. Both displayed coordinate tables and figure artists must show
accuracy changes `[0, 0, -100]` **percentage points**, not `[0, 0, -1]`.

The probability oracle is independent of notebook/helper/evaluator metrics and
does not fit another sklearn model. In the balanced toy design, manual/source
nuisance coefficients and intercept vanish by pair symmetry. With default L2
logistic C=1, coefficients `(a,-a)` satisfy
`a = 144 / (1 + exp(12*a))`. Bisection gives a swapped probability difference
`tanh(6*a)`. HTML uses absolute tolerance `5e-7` for six-decimal display rounding;
full precision probabilities and artists use `1e-7`, always `rtol=0`.

Fresh execution clears outputs/counts and runs in a new kernel on an in-memory
copy. Notebook cwd, history and executed copy live under pytest `tmp_path` (via
the module-scoped `tmp_path_factory`). Socket/DNS operations and model/network
client imports are denied inside that kernel. The source notebook bytes must
remain unchanged. No model API, encoder, downloads or real-data fit is used.

Negative controls reject swapped synchronized/eval-only labels, pp-to-fraction
unit corruption, a missing preview variant/ID (duplicate replacement), and
incorrect figure probabilities. Train-only preprocessing locks 24 scaler rows,
no eval IDs in train, and vocabulary `(source-0, source-1)`.

AP622 tests row/mapping permutations in a different notebook. AP632 instead
locks coordinate interventions and their rendered outputs; the row-order table
here is a retained control, not the primary claim. These tests close only the
offline representation-contract regression for week07:25. They do **not** close
real embedding-only/+manual/+source ablation, establish held-out AUC/APGR, prove
equivalence for arbitrary encoders, or replace independent review. Usage/cost
remain unknown (`null`); review status remains `not_reviewed`.
