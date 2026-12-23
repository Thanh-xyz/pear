# AP411 — chain missing-usage accounting notebook (offline)

Open `notebooks/chain_unknown_usage_accounting_offline.ipynb`. The shared view
`notebooks/chain_unknown_usage_accounting_view.py` constructs **22 locked synthetic
fixtures** and calls the real `src.chains.chain.run_chain` with injected fake
clients. No provider API, dataset, production pricing or production edits.

## What the tables mean

- `trace_known_subtotal_usd`: sum of observed complete **StepTrace** costs only;
  null if no complete observations. Never a replacement for `total_usd`.
- `total_usd`: production ChainResult total, null if any required cost is unknown.
- Independent oracle: integer cents in the fixture's declared provider ledger,
  summed using Decimal only when every required entry exists. The oracle is in
  notebook/tests, not a replacement production aggregation function.
- A hidden provider retry is a separate ledger entry, not a fabricated chain call.
  For `prior_attempt_usage_unknown`, current token counts stay known but that
  chain-call cost stays unknown. The current provider-attempt declared cost may
  appear in the ledger but is intentionally excluded from the **trace** subtotal.
  Ledger and trace rows have different granularity and must NOT be added together.
- `usage_missing=True` invalidates placeholder zero cost/tokens; explicit zero
  without missing flags is valid. Missing only cost does not erase valid tokens.
- All money is **synthetic/declared USD**, not inferred provider prices. Latency is
  synthetic response metadata only (not plotted or claimed as actual performance).
  No accuracy conclusion is drawn from scripted answers or Verify verdicts.
- No random sampling; seed 411 is provenance only. Fixture/source SHA-256 is
  displayed. Review defaults to `not_reviewed`.

Coverage: C0/C1/C2 complete/zero; C0/C1 cost/usage/prior-provider-retry unknown;
Analyze/Solve/Verify missing cost and usage; C2 Verify rejection then successful
Solve/Verify retry with full telemetry, missing first cost/usage, or hidden prior
provider usage. Expected: 54 chain traces, 57 declared ledger entries, 7 known
totals (including 3 genuine zeros), 15 unknown totals.

## Reproduce

```bash
.venv/bin/python -m pytest tests/test_chain_unknown_usage_accounting_notebook.py tests/test_chain_unknown_usage_cost.py -q
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/chain_unknown_usage_accounting_offline.ipynb
git diff --check
```

The helper blocks default-client construction and socket connect/DNS during
fixture execution; tests independently guard the same network entry points.
Run All produces three tables plus one two-panel figure, with known/all-call
denominators and explicitly labelled unknown totals, never zero-filled totals.
The notebook independently checks every result against declared ledger cents.

Scope: closes only offline cost-reconciliation evidence for week05 line 44 after
coordinator/independent review. Hard-set benchmark, resume execution, real
accuracy/cost/latency and wider chain-graph requirements remain open. AP344/AP392
prompt-size decomposition and AP393 production contracts are unchanged.
