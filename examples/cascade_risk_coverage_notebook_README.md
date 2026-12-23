# AP255 — fixed-policy risk/coverage notebook

Open [`../notebooks/81_cascade_risk_coverage_offline.ipynb`](../notebooks/81_cascade_risk_coverage_offline.ipynb)
and Restart & Run All using the repository `.venv` kernel. All inputs are a
deterministic synthetic fixture (no random sampling, seed not applicable).
There is no API/client, model download, billing, label collection or file export.
The helper `examples.cascade_risk_coverage_offline.run_example` is called once;
the full-cohort ledger, scatter plot and observation browser use its cache.
With ipywidgets installed, use the two multi-select controls (clear either for
an empty view). Without widgets, call `show_cached(policies=[...],
observation_groups=['known'])`; `None` selects all and `[]` selects none.

The ledger expands all four helper fractions into numerator/denominator/value
and preserves telemetry totals, known subtotals and unknown counts. The browser
distinguishes known, explicit unknown and missing final-answer observations;
all rows default to `not_reviewed`. Filtering does not recalculate risk or alter
the fixed full-cohort chart. Observed selective risk excludes unknown correctness;
unknown is not wrong. Coincident scatter points for the two loose policies are
deliberate. No lines, frontier, ranking, winner or deployment choice is inferred.
Latency is summed metadata for every invoked call, **not wall-clock**; USD is
synthetic metadata, **not billing**.

## Offline reproduction

From repository root:

```sh
.venv/bin/python -m pytest tests/test_cascade_risk_coverage_notebook.py tests/test_cascade_risk_coverage_offline.py -q
git diff --check
```

The notebook test executes a fresh kernel in memory without writing execution
artifacts outside the task scope; it also checks the saved outputs. The UI tests
block network entry points, spy on helper calls, compare all ledger fields with
the helper and check the hand-counted fixture oracle, empty selection and cache
immutability. The saved notebook includes HTML tables, PNG, fixture hash and
synthetic caveats.

## Checklist evidence boundaries

- **week04:39**: offline illustration of predeclared k=3 consensus policies and
  escalation, alongside a fixed k=2 comparator; no threshold changes.
- **week04:44**: full-cohort cumulative metadata latency and observed risk versus
  acceptance coverage; not a measured production latency/accuracy trade-off.
- **week08:33**: clean-kernel Run All evidence for this notebook only, not all
  notebooks in the repository.

Real val / prescribed sample evaluation, independently checked correctness,
missing-outcome handling, actual wall-clock latency, verified cost/usage and
held-out protocol remain outstanding. Do **not** tick live-evaluation checkboxes
or choose a deployment policy from this synthetic evidence. Templates are owned
by the coordinator and unchanged here.
