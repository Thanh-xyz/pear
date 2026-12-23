# AP281 — notebook for AP192 format/fallback replay

Open `notebooks/llm_format_fallback_offline.ipynb` from root or `notebooks/` and
Run All with the repository virtualenv kernel. It calls AP192 `run_example()`
once, with network/default-client guards. No API keys or dataset are needed.

The cached ID/condition filter defaults to `format-001` across all conditions;
`None` selects all six synthetic IDs. Every selection is `not_reviewed`.
Difficulty accepted/rejected, parse errors, client errors, fallback and final
tier are shown separately. Tier legend: 0 Local, 1 Flash, 2 Pro. The transition
matrix is paired by ID. Pro alone is not evidence of fallback.

Correctness comes only from the helper's independent synthetic per-ID/per-tier
observations. Comparisons report 5/6 observed pairs per intervention, not six
incorrect/correct predictions. These are mechanism fixtures, **not real-model
robustness**, solver inference, calibration or validation-set evaluation.
Week04:31–33 gains an offline observation UI only; :34 remains open.

Only 1/6 router metadata entries per condition is known for each metric.
Known subtotals must not replace strict totals, which remain null. Token counts,
USD and seconds here are invented fixture metadata, not measured billing or
latency. Unknown real costs/latency/robustness remain null.

Each run exports five CSV/JSON tables, a fallback-rate PNG, and a SHA-256 manifest
to a fresh timestamp/UUID child of
`data/processed/autopilot/20261222-sol2/artifacts/AP281/`. JSON preserves typed
nulls; CSV uses literal `null` (never zero). Manifest binds the helper, router,
presentation code, fixture/correctness hashes and exported payloads. No random
sampling is used. Existing runs are never overwritten.

Check:
`.venv/bin/python -m pytest tests/test_llm_format_fallback_notebook.py tests/test_llm_router_format_sensitivity_offline.py`

Tests execute a clean kernel, inspect saved outputs, deny network/default clients,
check parity, filters, null accounting, axes/legend and manifest payload hashes.

## AP6022 — explicit helper scope follow-up

AP4008 correctly attributed `notebooks/llm_format_fallback_view.py` to AP281:
its creation was outside AP281's original scope, not a cross-task false positive.
The AP6022 brief explicitly grants scope for that helper and its tests. The
follow-up reviews `filter_cached` (line 12), `build_view` (line 20), and
`export_view` (line 38), without changing routing rules or rewriting historical
gate decisions. See `data/processed/autopilot/20261222-sol2/artifacts/AP6022/`
for review evidence and check results; final acceptance remains coordinator-owned.
Regression coverage also checks fresh export directories, unchanged prior exports,
typed JSON parity, all payload hashes and source hashes. The missing historical
AP281 artifact directory is not needed to review the helper: tests export into
temporary directories and do not reconstruct historical run evidence.
