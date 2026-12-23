# AP676 — Verify oracle rendered-table regression

Run from the repository root:

```sh
.venv/bin/python -m pytest tests/test_verify_oracle_rendered_tables.py
```

This closes the **offline rendered-HTML regression layer** for week05 line 30
(Verify stop/retry and correction) and line 44 (chain comparison accounting).
It does **not** close any real-chain execution checkbox, the 20-hard-question
milestone, real billing/latency measurement, or chain selection. Existing AP203
and AP288 tests retain their separate harness, namespace and figure checks.

The test executes an in-memory notebook copy in a clean kernel. Network, DNS and
the default model factory are blocked before importing the example harness.
No notebook is saved; no shared artifact is written. Input hashes are checked
before/after execution. Only raw fixture/scoring and run ledgers are exported
from the kernel for an independent test oracle, never namespace DataFrames.

A standard-library HTML parser reads the actual `text/html` Styler output,
preserving `unknown` versus `False`. It checks all 28 run keys (ID/config/arm),
14 pair keys (ID/config), four seven-run summaries, and the selected pair view.
Call counts, retries and Verify rounds come from ledger steps; correctness comes
from prelocked attempt scoring. Final Solve accuracy and accepted/delivered
Solve accuracy have separate graded denominators; missing grades are not false.
Every pair delta is observed minus oracle. Costs remain `unknown`, distinct
from the explicit synthetic $0.001/call sensitivity; latency is synthetic too.
No p50/p95 live-latency claim is made by this regression.

Six HTML-only negative controls must fail reconciliation: inverted call delta,
changed delivered graded denominator, zeroed run cost, zeroed pair cost delta,
synthetic substituted summary cost, and erased final Solve grade. Numeric
comparison allows only Styler's six-decimal rendering precision. Random Styler
table IDs are intentionally ignored, while column names and population keys
are checked. No production policy, fixture, gold, notebook or ledger is changed.
