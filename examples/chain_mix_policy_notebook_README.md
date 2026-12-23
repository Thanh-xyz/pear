# AP308 — C2 / C2-mix paired offline notebook

Open [`../notebooks/chain_mix_policy_offline.ipynb`](../notebooks/chain_mix_policy_offline.ipynb)
and Run All with the repo virtualenv kernel. The notebook imports `run_example`,
`comparison_tables` and the fixed fixture/hash from `examples.chain_mix_policy_offline`;
it does not replace scoring or routing. No API key, model API, source dataset or network needed.

- Five synthetic IDs, ten runs, 46 dispatch calls; exact fixed fixture (no RNG).
- Edit `SELECT_ID` / `SELECT_CONFIG`; rerun the cached view cell (no new chain calls).
  `filter_pairs` preserves both configs; `filter_cached` exposes ordered prompts,
  response, step, attempt, actual/expected/trace tier and telemetry. Unknown selectors are empty.
- All review status defaults to `not_reviewed`. Correctness uses explicit independent
  fixture gold, **not** Verify. The harness reconciles ledger against every trace/total.
- Unknown telemetry remains in tables; strict totals stay unknown if any call is missing.
  Known-only means/quantiles have explicit known/unknown denominators (4/5 known per config).
- Synthetic `mix_not_cheaper`: C2 USD 0.30 / 3 calls / 1 Verify versus mix
  USD 0.34 / 7 calls / 3 Verify; mix accepts an incorrect answer.
- Paired delta chart labels the missing ID unknown. Negative deltas are signed differences,
  so that axis crosses zero; absolute Verify-count bars start at zero. All axes carry units.

Run `.venv/bin/python -m pytest tests/test_chain_mix_policy_notebook.py`.
Tests execute NotebookClient from a fresh kernel, inspect saved outputs, block default
client/network, compare cached filters and independently sum a ledger's cost.
Week05 lines 39/44: offline interface only; real validation and C0/C1 are not closed.
