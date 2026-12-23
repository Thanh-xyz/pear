# Local contribution notebook — AP310

Open `notebooks/cascade_local_contribution_offline.ipynb`, select the repo Python
environment and Run All from a clean kernel. No credentials, downloads or model
clients are needed. **Run serially, never concurrently with cascade calls**:
the existing offline harness uses a scoped `TIERS` override, restored on errors.

The notebook imports `examples.cascade_local_contribution_offline`; presentation
helpers live in `notebooks/cascade_local_contribution_view.py`. It does not copy
runtime routing, audit or gold rules. The synthetic fixture is canonically hashed
(sorted compact JSON including gold, responses, telemetry and configs), with a
fixed schedule and no RNG/seed. It runs once; filters only use cached results.

Edit `selected_id` / `selected_config` and rerun the selector cell. All selected
tables, counts and the chart refresh; paired deltas retain both branches even
when only one config is shown. Selected examples default to `not_reviewed`.
Vote index is zero-based, one row per consumed call; all 3 tiers × 3 votes ×
2 configs are shown, including genuine zero calls but never zero-filled costs.

Expected fixture: 5 paired IDs, 10 arm rows, 45 total calls. Three-tier makes
27 calls (15 local / 9 Flash / 3 Pro); two-tier makes 18 (0 / 15 / 3).
Thus local avoids 6 Flash calls and 0 Pro calls but adds 15 local calls.
Correctness is 4/5 versus 5/5 against independent synthetic gold. In particular,
`local_wrong` is an incorrect accepted consensus, not evidence of correctness.
`local_disagrees_pro` demonstrates additive latency on escalation to Pro.

Delta sign is **two-tier minus three-tier**. Cost and latency have 4/5 known
paired IDs, 1/5 unknown; correctness has 5/5 known. Resource bars omit unknown
values and explicitly annotate unknown, rather than plotting zero. Signed bars
use a visible zero baseline. Latency is synthetic serial call sum, not measured
wall-clock latency; known partial sums are not complete totals. Aggregate cost
and latency in both arms are unknown. No significance/prevalence claims.

This addresses only week07 line 27's offline local contribution illustration
and week04 line 44's cumulative latency explanation; no thresholds, router
choice, live API cost, production quality or human review is certified.

Check: `.venv/bin/python -m pytest tests/test_cascade_local_contribution_notebook.py`
and `git diff --check`. Tests execute a fresh offline kernel, reconcile the
ledger, exercise the real filter cell, inspect plotted values, and inject errors
into each branch to verify `TIERS` restoration without changing production code.
