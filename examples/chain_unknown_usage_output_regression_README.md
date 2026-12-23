# AP627 — notebook accounting output regression (offline)

Run from the repository root:

```sh
.venv/bin/python -m pytest tests/test_chain_unknown_usage_output_regression.py tests/test_chain_unknown_usage_accounting_notebook.py -q
```

The new test declares its own schedules, integer-cent provider ledger and token
expectations, without importing the production trace reducer or AP411 fixture
generator as an oracle. Decimal comparisons check the actual saved pandas HTML
and HTML emitted by Run All in a fresh kernel: 22 summary cases, 54 chain traces,
and the six-row provider drill-down. An appended, test-only display also checks
all 57 provider ledger entries. That display does not modify the source notebook.

Seven complete totals include three valid zero totals; fifteen remain unknown.
A prior hidden provider retry leaves the current 7/3/0 tokens known, but makes
complete chain-call cost unknown. Provider attempts and chain retry rounds are
different granularities, never additive tables. Known subtotals are not totals.

The display wrapper captures the figure the notebook actually displays, checking
its seven total markers, fifteen unknown labels, subtotal bars, call counts and
USD/calls units. Negative controls corrupt HTML and captured artists: unknown to
zero, subtotal to total, and omitted retry/count. Each must fail the checker.

Kernel execution and notebook export use pytest temporary directories, with
read-only source symlinks. Socket access is blocked inside the fresh kernel;
AP411 also forbids default clients. No API, downloaded dataset or credentials
are needed. The source notebook and helper are unchanged.

Scope: only the offline cost-output evidence for week05:44. This does not close
the hard-set run at :43, C2-mix evaluation, accuracy, real cost per question,
latency p50/p95, or independent review. Saved provenance hashes are historical,
truncated display values, not asserted to be current source hashes.
