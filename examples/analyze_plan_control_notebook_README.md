# AP269 — cached Analyze → Solve inspection

Open [Notebook 95](../notebooks/95_analyze_plan_control_offline.ipynb) and Run All
with the repository environment. It calls
[`run_example`](analyze_plan_control_offline.py) exactly once, guarded against
network and default-client use. There is no live API, key, new Analyze experiment,
prompt change, gold change, or new correctness rule.

The locked AP193 fixture covers four string IDs × two configs (`C2`, `C2-mix`) ×
three plan conditions (`useful`, `neutral`, `wrong`): 24 runs, eight paired rows,
120 calls. Every run has Analyze → Solve → Verify → Solve → Verify. The notebook
preserves raw helper rows, paired rows and runs, exposes fixture/scoring SHA-256,
and reconciles row/result/ledger/trace totals and telemetry. Missing thinking
tokens, cost and latency remain null; token counts are artificial fixture values.

The correctness-count chart labels its denominator (four runs per condition and
config), has a zero baseline and config legend. Verify is fixed false/true,
independently of correctness; it is not a gold oracle. The solution and verdict
table must not be interpreted as measured real-model performance.

For inspection edit `selected_id`, `selected_config`, `selected_condition` in the
last cell, then rerun only that cell. `None` selects all, unknown values give an
empty schema-preserving table. `filter_cached` returns an isolated view with
`not_reviewed`, actual prompts, responses, parsed verdicts, tier/attempt and
telemetry. It cannot invoke the harness and does not mutate cached traces.
The default shows one ID/config across all three conditions (15/120 calls).

Run regression checks from the repository root:

```bash
.venv/bin/python -m pytest tests/test_analyze_plan_control_notebook.py tests/test_analyze_plan_control_offline.py
git diff --check
```

Tests execute a fresh kernel, check saved HTML/PNG outputs, replay with blocked
network/default client, spy on the single harness call, compare exact helper
records and hashes, and verify all 24 filter combinations and null telemetry.
This closes only the offline Week 5 inspection interface, **not** the exercise
of running 20 real hard questions. Full-solution synthetic research traces do
not change the proxy hint protocol. No validation-set efficacy claim is made.
