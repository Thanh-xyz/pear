# AP623 — AP391 output regression (offline)

Run from the repository root:

```sh
.venv/bin/python -m pytest tests/test_route_label_uncertainty_output_regression.py -q
```

The test starts a fresh Jupyter kernel, discards saved outputs, denies outbound
socket/DNS operations and executes the unchanged AP391 notebook. It parses the
four actual HTML displays (per-ID, summary, denominators, singleton matrix), and
captures image arrays, cell annotation text/positions, axes and colorbar labels
at `display(Image(...))`, before the figure is closed. Neither the evaluator nor
the notebook namespace supplies the expected bounds.

A frozen three-ID fixture independently enumerates all eight acceptable-label
assignments. Each assignment contributes exactly three confusion entries.
Marginal route counts/rates and each of the 12 confusion cells are checked
against exhaustive extrema. `all_valid_pairs` stays 3; `solvable_pairs` ranges
from 2 to 3. Label 3 remains unsolvable, never missing or under-route. Rates use
the fixed denominator 3, not independently chosen solvable endpoints.

All-MIN sums to 0 and all-MAX to 6: neither is a jointly feasible three-ID
matrix. These are sharp marginal bounds, **not confidence intervals**, and do
not select or change gold or reviewer decisions. The 12-ID singleton probe
collapses every confusion-cell min/max to 1 and displays that deterministic
matrix. This is synthetic verification only, not held-out evaluation or manual
review of the 30 under-route / 20 over-route cases (week07:13–14).

Eight negative controls corrupt a heatmap cell, annotation, label-3 caption,
colorbar denominator, per-ID label-3 route, denominator HTML, summary HTML or
singleton HTML; each must fail the same presentation checker. Originals are
rechecked to avoid mutation contamination.

Optional local evidence export (does not modify the source notebook):

```sh
AP623_ARTIFACT_DIR=data/processed/autopilot/20261222-sol2/artifacts/AP623 \
  .venv/bin/python -m pytest tests/test_route_label_uncertainty_output_regression.py -q
```

This writes `executed.ipynb` and `presentation.json`. No API/model call, labeling,
gold/split change, or adjudication occurs. Provider usage/cost is unknown/null,
not inferred as a measured zero. Jupyter's local kernel transport remains
available; network denial applies inside the execution kernel.
