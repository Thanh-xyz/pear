# AP284 — offline validation lock notebook

Open [`../notebooks/cache_validation_lock_offline.ipynb`](../notebooks/cache_validation_lock_offline.ipynb)
using the repository `.venv` Python kernel, then **Restart Kernel → Run All**.
Root and `notebooks/` working directories are supported. No API key or model
download is needed. Do not use this synthetic example to choose production theta.

The notebook calls AP128 `run_example(output_dir=...)` once, with an explicit
directory under `data/processed/autopilot/20261222-sol2/artifacts/AP284/`.
`src.reporting.new_report_run` supplies a unique timestamped run ID. Each run
creates a new directory, never overwrites a prior lock, and never writes AP128's
default artifact. The helper performs validation selection, exclusive lock
creation and single-policy holdout replay in that order. Later notebook cells
only display cached tables or replay the same lock against counterfactual
holdout labels/answers. They do not call selection or change production helpers.

Outputs: six validation candidates; locked policy, policy rules and hash;
validation/holdout manifests (6 IDs and 3 groups each); holdout metrics with
query and evaluated-hit denominators; stacked outcome chart; counterfactual
invariance table. Each run keeps helper JSON/CSV, `outcomes.png`, `tables.html`,
and `invariance.json`. The notebook contains saved HTML/PNG outputs as well.
Full fixture data is not displayed. Hand-authored samples remain `not_reviewed`.
No random sampling: seed is not applicable; fixture hashes establish identity.

Run checks from repo root:

```bash
.venv/bin/python -m pytest tests/test_cache_validation_lock_notebook.py tests/test_cache_val_lock_offline.py
git diff --check
```

Tests execute all cells in a fresh kernel with socket/DNS network operations
denied, also execute with instrumented helpers, check persisted-before-replay,
one selection only, helper/table parity including saved HTML, disjoint IDs/groups,
mutation-invariant lock, exclusive creation and integrity rejection. Timing fields
are deliberately excluded from deterministic comparisons.

Scope: presentation of **offline select-then-lock** in week05:56 only. Synthetic
theta 0.95 with number guard is not an optimal real threshold. Raw helper lookup
times are local single-pass incidental measurements, not model/encoder/network
or end-to-end latency. Real latency, cost and usage are unknown. The 100 Flash
pairs and deployment theta remain class B work; no weekly collection checkbox
should be marked complete from this notebook. Hash integrity is not a signature
or protection against deliberate rewriting of code and manifests.
