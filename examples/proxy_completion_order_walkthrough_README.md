# AP713 — completion-order notebook (offline)

From the repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/proxy_completion_order_walkthrough_offline.ipynb
.venv/bin/python -m pytest tests/test_proxy_completion_order_walkthrough_notebook.py tests/test_proxy_concurrent_stats_reconciliation.py -q
.venv/bin/python -m py_compile notebooks/proxy_completion_order_walkthrough_view.py
git diff --check
```

Open [the executed notebook](../notebooks/proxy_completion_order_walkthrough_offline.ipynb).
The adapter imports production app/pipeline/store and chain logic, replacing only
the stateless router and generation clients. One TestClient shares one real
SQLite-backed pipeline across six independent requests. All six solver calls
enter before any release; finite Events enforce completion Q5,Q3,Q1,Q4,Q2,Q0
after submission Q0…Q5. No sleeps, Internet sockets/DNS, HTTP network transport,
default inference, cache lookup or cache insertion are permitted.

The notebook's four HTML tables show submission/completion/persist ranks,
HTTP UUID, synthetic answer, tier/mode, cost USD and token counts; observed
checkpoints reconcile successful responses, committed SQLite rows and /stats.
Persist rank comes from SQLite row ID. Production stores question hashes, not
HTTP UUIDs: the one-to-one bridge is each unique synthetic question hash, not a
positional zip. SQLite persistence precedes HTTP completion. Read-only SQLite
connections close after each snapshot; finally releases all workers on failure,
executor joins them, TestClient exits, store closes and temporary files vanish.

Coverage: local/flash/pro 2 each; full 4, hint 2 (no pro hint); cost known 5/6,
input tokens known 5/6, output known 6/6. USD 0.017 is only a known subtotal;
full cost and savings are unknown. Fixture hash is printed; no random sampling
or seed is needed. Examples are synthetic/not_reviewed, not provider prices or
quality evidence. The HTML regression executes a fresh kernel and parses cells,
and a fault-injection test verifies worker cleanup and restored socket guards.

This closes only the notebook illustration of concurrency for week06 POST and
stats (lines 32/34), not the entire week checklist. It complements
[AP194](proxy_concurrent_stats_README.md), rather than replacing its integration
test or claiming live interoperability/load capacity. No production edits,
runtime pins, collector, benchmark test-once, conversations, cache stampede or
SQLite reopen lifecycle are involved.
