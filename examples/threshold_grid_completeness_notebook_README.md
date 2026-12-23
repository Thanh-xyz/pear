# AP388 — threshold grid completeness notebook (synthetic, offline)

Open [`../notebooks/threshold_grid_completeness_offline.ipynb`](../notebooks/threshold_grid_completeness_offline.ipynb).
It imports the [AP319 harness](threshold_grid_completeness_offline.py), which uses
the existing simulator, production dispatch and selectors; no selector is reimplemented.
The 4-ID fixture is synthetic, deterministic (seed not applicable), and `not_reviewed`.

## Reproduce from the repository root

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/threshold_grid_completeness_offline.ipynb
.venv/bin/python -m pytest tests/test_threshold_grid_completeness_notebook.py tests/test_threshold_grid_completeness_offline.py -q
git diff --check
```

Requires the existing repository environment with pandas, numpy, matplotlib,
nbformat, nbconvert, ipykernel and pytest. No model, download or API key is needed.
The execution test denies socket networking and runs cells in an empty temporary
working directory, with an explicit repository-root override. Notebook execution
does not write datasets or additional artifacts.

The plot explicitly displays the figure and registers IPython's PNG formatter
when absent: the Agg backend alone can otherwise save only a text representation.
An existing formatter (including the export-regression instrumentation) is kept.
Clean-kernel execution must save exactly one PNG; tests retain that assertion.
The locked switching witness is 0.2; 0.25 and its next representable float have
the same dispatch and must not be presented as a switching boundary.

## Evidence and limits

- Grid × constraint table: reference 15 thresholds / 5 policies versus sparse
  3 thresholds / 3 policies. Dispatch table names the selected tier for each ID.
- Under the synthetic budget of 3 USD/1000 queries, accuracy is 1.00 at
  0.002 USD/query (2 USD/1000), versus sparse 0.75 at 0.00275 USD/query
  (2.75 USD/1000). Target accuracy 0.95 is feasible only on reference.
- Costs are selected-tier synthetic costs, not cumulative cascade or billed cost;
  accuracy denominator is all 4 synthetic IDs, never a filtered subset.
- Exact hex and repr columns distinguish score equality from nextafter. Score
  `>= threshold` includes equality; immediately above 0.2 the first ID moves from
  Local to Flash. No illegal post-1 threshold is introduced.
- Tests compare every policy and its metrics with AP319's independent rational
  interval oracle, and compare actual scatter coordinates and boundary dispatch.
- Saved clean-kernel outputs include fixture and source SHA-256; provider cost,
  token usage and measured latency remain unknown (`null`).

This supports **only the offline illustration/function check of week04:48**.
It does not complete real-data threshold optimization, calibration, validation
evaluation or router choice (week04:51), and changes no production thresholds.
Attainable policies mean one shared threshold in [0,1] for this fixture, not all
possible per-ID policies or generalization guarantees. Independent coordinator
review is still required; saved outputs do not constitute human review.
