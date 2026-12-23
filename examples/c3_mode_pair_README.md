# C3 hint/full runtime parity — offline only

Run from the repository root:

```bash
.venv/bin/python -m examples.c3_mode_pair_offline
.venv/bin/python -m pytest tests/test_c3_mode_pair_offline.py
```

The example invokes the real `src.chains.chain.run_chain` with a fresh scheduled
fake factory for **each question × mode**. Four locked question pairs cover first
Verify pass, one feedback-driven retry, retry exhaustion, and missing telemetry.
Schedules are fixed before either branch executes; both branches receive identical
Analyze/Solve/Verify responses and metadata. Exact pre-Tutor trace and dispatch
ledger equality includes prompts, order, attempts, feedback and tiers. Tutor
prompts consume only their own verified solution, never another branch's output.

`run_example()` returns fixture/trace hashes, paired checks, complete runtime
results and prompt ledgers, plus 24 accounting rows: four questions × two modes ×
three stages (`pre_tutor`, `tutor`, `total`). `accounting_table()` is the pandas
view. Each stage reports calls, input/output/thinking tokens, cost, latency and
per-metric unknown-call counts. Thinking tokens remain separate from output.
Missing observations propagate `None` (JSON `null`), never zero. An empty Tutor
stage after failed Verify has zero calls and structural zero overhead: no call
occurred, not an unmeasured call. Nonempty runtime totals are reconciled against
trace sums. Latency is the sum of scheduled call metadata, **not wall-clock**;
costs are synthetic metadata, **not provider prices or billing**.

Failed Verify never calls Tutor. The example's top-level `final_text` is `None`
unless verified Tutor execution succeeds. The existing runtime returns a failure
message in its own `final_text`; this is preserved verbatim in `result` and
separately exposed as `diagnostic_text`, never presented as a successful answer.
No runtime behavior or routing labels are changed.

**Limitations:** Fake answers do not prove pedagogical quality, correctness,
or that hints avoid revealing answers on real data. These are plumbing/parity
and accounting checks only. No rubric scoring, judge replay, grading packet,
API request, key/config/catalog loading or real benchmark is performed. This
does **not** complete generation of 20 real questions in both Tutor modes.
Independent review and real-data validation remain coordinator-owned.
