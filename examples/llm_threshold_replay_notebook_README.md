# Single-batch threshold replay notebook (AP163)

Open [`72_llm_threshold_replay_offline.ipynb`](../notebooks/72_llm_threshold_replay_offline.ipynb).
Run All from a fresh Python kernel: one shared `collect_batch()` invocation creates
AP108's immutable `LockedBatch` using seven synthetic replies. No live client is used.
Five replies have valid difficulty ratings; malformed JSON and a client failure
always fall back to Pro, even at threshold zero. Tier codes are not gold labels.
All rows default to `not_reviewed`.

After collection, edit `GRID` and rerun the grid cell (and artifacts cell to save),
or call `show_grid(batch, (0, .4, .8, 1))`. This only calls shared `replay_batch`.
The collection cell is guarded: rerunning it in the same kernel reuses the batch.
A kernel restart deliberately requires fresh synthetic collection. The heatmap
and fallback table contain routing decisions, not new generation attempts.
The notebook does not copy routing/threshold logic or change production settings.

Router accounting is stored **once per original batch**, not summed over grid
columns. Seven generation attempts include the failed attempt. Missing token
usage, unit price, cost (USD), and latency (seconds) remain JSON `null`; no live
performance or billing measurement is available. Scores are **uncalibrated
heuristics, not correctness probabilities**. Synthetic examples are not validation
data and cannot select a production router or threshold.

Artifacts under `data/processed/autopilot/20261222-sol2/artifacts/AP163/`:
`thresholds.csv`, `fallback.csv`, `threshold_heatmap.png`, `accounting.json`, and
their SHA-256 `manifest.json`. Fixture hash is separately displayed and stored in
accounting. CSV blanks are missing values, not measured zeros. Construction is
deterministic, so random seed is not applicable. The helper source remains
[`llm_router_threshold_replay_offline.py`](llm_router_threshold_replay_offline.py).

Clean execution and tests (repo root):

```sh
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/72_llm_threshold_replay_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_llm_threshold_replay_notebook.py
git diff --check
```

Tests execute the code cells with network/DNS and default model factories denied,
count actual fake generation calls, then forbid all further rating to exercise
grid permutation, extension, repeated replay and repeated collection/view cells.
They check shared-helper parity, fallback at zero, null telemetry, artifact hashes,
axes/legend and saved clean-kernel execution outputs. They do not certify real data.
