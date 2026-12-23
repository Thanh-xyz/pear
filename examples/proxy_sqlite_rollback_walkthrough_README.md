# AP711 — offline SQLite rollback walkthrough

From the repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/proxy_sqlite_rollback_walkthrough_offline.ipynb
.venv/bin/python -m pytest tests/test_proxy_sqlite_rollback_walkthrough_notebook.py tests/test_proxy_store_transaction_failure.py -q
.venv/bin/python -m py_compile notebooks/proxy_sqlite_rollback_walkthrough_view.py
git diff --check
```

Notebook: [SQLite abort / rollback / recovery](../notebooks/proxy_sqlite_rollback_walkthrough_offline.ipynb).
Adapter: [shared presentation logic](../notebooks/proxy_sqlite_rollback_walkthrough_view.py).

Six deterministic synthetic cases combine empty / known / unknown cost seeds
with BEFORE / AFTER INSERT triggers. Each trigger inserts a shadow row and
raises ABORT inside SQLite, using the same fault contract as AP373. No mock of
RequestStore is used. The notebook reads actual committed snapshots through
independent connections and checks the original connection too. It checks
transaction and lock release, unchanged rows/stats after failure, one successful
write on the same store, and identical full rows/stats after close/reopen.

Three HTML tables show 24 event checkpoints, all stats including per-tier counts
and shares, and committed synthetic rows. Counts distinguish public attempts,
successes, failures and persisted rows. NULL stays unknown. USD savings use a
synthetic 1 USD/request baseline, not a price claim. Fixtures are deterministic;
spec and production hashes are displayed. No figures or manual sample review.

The existing AP697 independent oracle is reused on **SQL-read** rows; its HTTP
helper is never invoked. No HTTP client/app/server/model API is constructed.
All SQLite connections close before private TemporaryDirectory cleanup. Tests
execute the notebook in a clean kernel with network guards, inspect real HTML,
audit database paths/closure and reject inflated persisted/total counts.

This addresses only week06:34's offline notebook fault-recovery evidence, unlike
AP697's ordinary persistence walkthrough. No production, gold, audit policy or
shared tracking files are changed. Not a claim about power loss, process crash,
disk-full, failed commit, concurrent processes or end-to-end proxy acceptance.
