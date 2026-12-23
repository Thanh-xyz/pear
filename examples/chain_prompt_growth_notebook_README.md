# AP392 — rendered chain prompt growth

[Notebook](../notebooks/chain_prompt_growth_offline.ipynb) calls
[`run_example`](chain_prompt_growth_offline.py) from AP344 exactly once.
That harness invokes the shared `src.chains.chain.run_chain` with scripted clients.
No production chain or prompt is changed. No API/network/default client is permitted.

## Reproduce locally

From the repository root with existing dependencies (do not install implicitly):

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/chain_prompt_growth_offline.ipynb
.venv/bin/python -m pytest tests/test_chain_prompt_growth_notebook.py tests/test_chain_prompt_growth_offline.py -q
git diff --check
```

The notebook also supports an explicit `AP392_REPO_ROOT` when executed from another
directory. It writes no datasets or auxiliary artifacts during Run All.

## Reading the view

- Four schedules: no_retry/one_retry/many_retry/long_feedback = 4/6/10/10
  invocations (30 total). Every ledger row has schedule, local call index,
  step/tier/attempt, full SHA-256 and both text-size metrics.
- Components are question, complete serialized analysis, current solution,
  matching previous Verify feedback and non-payload overhead. Marker delimiters
  are counted in payloads; feedback wrapper is overhead. Attempts are never
  merged; failed Verify feedback appears only on the following Solve attempt.
- The 8-panel stacked chart shows one bar per call, absolute Unicode characters
  (top) or UTF-8 bytes (bottom), with zero baselines and component legends.
  Panel titles state call counts and totals. `plot_tables` retains plotted data.
- Change schedule/step/attempt in the filter cell; None selects all steps/attempts.
  The unfiltered 30-row ledger is preserved. Outputs show sizes/hashes, not full prompts.
- Provenance hashes the entire deterministic harness result, the harness, chain,
  and prompt sources. Seed is null (no randomness); review is `not_reviewed`.

## Do not interpret as measured cost

All token/USD/latency fields from the fake client are **synthetic fixtures**.
`measured_real_tokens`, `measured_real_cost_usd` and measured latency stay null.
Equal 10-call schedules use equal fixture usage but have unequal input text sizes.
Unicode characters and UTF-8 bytes are **not tokens**: no conversion, API price,
bill estimate, or provider latency can be inferred here. Scripted Verify success
does not assess model correctness. This closes only offline trace/overhead
presentation, not the week05 live accuracy/cost/latency/Verify-results table.
