# AP181 — SYNTHETIC offline reconciliation notebook

[Notebook 75](../notebooks/75_simulation_reconciliation_offline.ipynb) imports
`eval.simulation_reconciliation.reconcile_simulation_execution` directly. It does
not reimplement AP070, normalize real logs, call a model, read val/test data,
write report/results, or authorize test-once. All examples are **not_reviewed**.
The deterministic fixture (seed metadata 181; no randomness) and evaluator have
SHA-256 provenance printed in the notebook.

## Reference numbers

Each side has 6 synthetic records: 5 matched configuration/ID pairs, 1
simulation-only and 1 execution-only ID. All 5 matched pairs have findings;
findings are not necessarily wrong answers. Coverage denominator is 5, not 7.

| Metric | Eligible / matched | Mean execution − simulation | Unit |
|---|---:|---:|---|
| Correctness | 3/5 | −1/3 | fraction (−33.33 percentage points) |
| Cost | 4/5 | +0.005 | USD per eligible pair |
| Latency | 3/5 | +1/6 | seconds per eligible pair |

Correctness-complete accuracy is 2/3 simulated vs 1/3 synthetic execution.
002 has unknown simulated correctness and missing execution cost/latency.
003 has an explicitly blank response and timeout: correctness stays unknown,
despite the supplied false flag. Its synthetic observed-wall-clock latency is
incompatible with modeled replay latency; no delta is manufactured. 001 uses
seconds vs milliseconds to exercise the evaluator's unit conversion. Missing
telemetry is never zero-filled. Cost means are not full bills. The figure plots
coverage, not accuracy. Comparable latency is modeled replay, **not deployment
wall-clock**. Fixture-defined discrepancies cannot establish real causes.

## Reproduce and inspect saved outputs

From repository root, using the repository Python kernel:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/75_simulation_reconciliation_offline.ipynb
.venv/bin/python -m pytest tests/test_simulation_reconciliation_notebook.py tests/test_simulation_reconciliation.py
git diff --check
```

Run All starts with a fresh kernel, saves tables and one inline PNG, and writes
no benchmark/report files. Tests validate notebook JSON, recompute the fixture
through the public API, assert hand-calculated denominators/deltas/nulls, and
compare saved summary metrics to actual execution. No CI/bootstrap is computed.
See the [AP070 contract](simulation_reconciliation_README.md) for canonical
normalization, semantics, and limits. This closes only the week06 offline
illustration; real-log reconciliation and benchmark acceptance remain pending.
