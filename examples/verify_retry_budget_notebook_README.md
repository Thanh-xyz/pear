# AP283 — retry-budget presentation (offline only)

Open `notebooks/verify_retry_budget_offline.ipynb` from the repo root or `notebooks/`
and Run All with the repo Python kernel. It invokes AP189 `run_example()` once,
then checks full schedule prefixes and uses cached pandas tables for all views.
The harness, scoring and production retry setting are unchanged.

The complete grid is seven synthetic IDs × C2/C2-mix × extra retry budgets 0/1/2:
42 rows, 28 adjacent-ID/config pairs and 28 full-prefix checks. Budget zero still
performs one Verify. Tables expose correctness separately from Verify acceptance,
calls, Verify rounds, synthetic cost (USD), synthetic latency (seconds), and
same-ID/config adjacent-budget deltas. Missing answers/meters stay null. Accuracy
has five scored IDs out of seven; latency quantiles are known-only (5/7).
Full-cohort cost/latency totals are unknown, not sums of known subsets.

The six-panel figure separates added calls from added correct answers, displays
the stubborn ID's rising synthetic cost/latency without quality gain, and shows
Verify-round histograms for all seven IDs per config/budget. Wrong acceptance and
early stopping are also visible in ID tables. No monotonicity assumption or
deployment budget recommendation follows from these artificial schedules.

Each execution writes bounded HTML/JSON tables, a PNG and a provenance manifest
into a fresh timestamped directory **only** under
`data/processed/autopilot/20261222-sol2/artifacts/AP283/`. Uses the shared
`new_report_run` naming helper without writing shared report indexes. No fixture
prompts or full response ledgers are exported. All selections are `not_reviewed`.

Check with:

```
.venv/bin/python -m pytest tests/test_verify_retry_budget_notebook.py tests/test_chain_retry_sweep_offline.py
git diff --check
```

Tests cover a fresh kernel, saved inline HTML/PNG, helper parity, null accounting,
paired deltas (including a decrease), cached filtering, export paths and in-kernel
network/default-client rejection. Week05:44/:62 offline presentation is covered;
the real hard-val run (:43), real costs/latencies and official C0–C3 figures remain
open. No API, secret, production max-retry change, or real policy selection.
