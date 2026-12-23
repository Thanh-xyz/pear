# AP279: offline arrival-order notebook

Open `notebooks/cache_arrival_order_offline.ipynb` with the repository `.venv`
kernel and Run All from a fresh kernel, starting at the repository root or
`notebooks/`. The notebook imports AP190's `run_example()` unchanged; the real
pipeline/cache run under its fail-closed offline guard with fake clients.

Six isolated runs = three fixed permutations × cache enabled/disabled, four
requests each. Sequence positions are zero-based. The matched comparison joins
by `(order, id)`; it never matches arrival positions. Entry lineage includes
source entry ID and exact/semantic match, plus separate entry/answer correctness.
The complete sequence history and actual fake-backend call ledger are displayed.

Change `selected_order` / `selected_cache_enabled` and rerun only the selection
cell to filter stored output without replaying. `select_output()` returns a copy.
The setup cell explicitly replays when rerun. All samples remain `not_reviewed`.
Fixture/helper/replay SHA-256 are printed; no RNG is used (seed not applicable).

Expected cache-enabled calls: 2, 1, 2; cache-disabled: 4 each. Changed answers
versus the matched baseline: 0, 1, 1. Each denominator is four requests, not the
number of backend calls. Price, usage and model latency are null/unknown.

This covers only offline cache–pipeline interaction (week06:22), not the live
benchmark (week06:52), concurrency (AP194), or repetition frequency (AP258).
No HTTP or local model backend is used; synthetic outputs must not enter official
benchmark tables.

Checks:
```
.venv/bin/python -m pytest tests/test_cache_arrival_order_notebook.py tests/test_cache_arrival_order_offline.py -q
git diff --check
```
