# AP384 — notebook AP312, synthetic only

Open [the notebook](../notebooks/cascade_cross_tier_dependence_offline.ipynb).
Run from the repo root or notebooks directory; no API/client or data download.
The missing notebook/test listed in the brief are the new deliverables, not missing dependencies.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cascade_cross_tier_dependence_offline.ipynb
.venv/bin/python -m pytest tests/test_cascade_cross_tier_dependence_notebook.py tests/test_cascade_cross_tier_dependence_offline.py -q
git diff --check
```

The notebook imports AP312 `run_example` once, which calls the real cascade with
fixed synthetic responses. Presentation tables/filter/plot live in
`notebooks/cascade_cross_tier_dependence_view.py`; no second cascade implementation.
AP312 harness, router, thresholds and gold are unchanged.

Fixture SHA256 (canonical complete potential tapes):
`5276ca562182f9c84d6fb464726126ee815a336d39020b802eff5dafbea9e4f8`.
No randomness; seed not applicable. ID/gold remain strings. Default selected ID
q04, regime all; edit the selector cell and rerun for other/empty combinations.
Viewing does not constitute review: rows default to `not_reviewed`.

Potential tables show identical per-tier consensus/correctness, per-position
correct votes and vote-shape histograms over eight potential tapes. They include
undispatched tapes and never count those as calls. Actual ledger reconciles
36/42 calls, .144/.744 synthetic USD and 48/72 cumulative serial synthetic seconds.
Conditional Flash correctness is 4/4 versus 0/4, final correctness 6/8 versus 4/8;
Pro 0/0 is unknown. The four-panel chart labels denominators and units; bars start
at zero. Actual price, billing, token usage and wall-clock latency remain unknown.

Tests execute a clean kernel with network/default-client traps, compare payload
to AP312 and independent finite-count oracle values, test every ID/regime filter
including empty matches, plot heights/axes, saved PNG output and input immutability.
This is offline evidence for week04:39,44, not real-model/200-sample acceptance,
and does not imply marginal accuracy predicts real cascade performance.
