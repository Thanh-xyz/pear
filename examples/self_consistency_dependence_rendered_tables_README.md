# AP677 — rendered dependence tables (offline only)

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_self_consistency_dependence_rendered_tables.py
```

This adds the actual `text/html` presentation regression missing from the
AP202 harness and AP287 notebook semantic checks. It does not modify their
fixture, gold, cascade, notebook, or saved output.

The test runs all code cells in a fresh kernel from both the repository and
notebook directories. Saved outputs are discarded. Only an in-memory copy is
changed: the existing filter is set to all IDs so the actual displayed ledger
includes every dispatched stage. Network connections, DNS and common live
client imports are denied before the harness imports. No notebook is written.

A standard-library HTML parser reads actual table cells and headers. Expected
counts come from an independently pinned finite response tape with gold `42`,
not from harness summaries, diagnostics or captured dataframes. It checks:

- Six position rows: each local position has accuracy 2/8 in both regimes.
- Six pair rows: `both_wrong` is 4/8 versus 6/8; `same_wrong` is 0/8 versus
  4/8 for each of the three position pairs. These are different events.
- Twelve metric rows: accepted-wrong is 0/8 versus 4/8, despite matched
  marginal accuracy. Conditional wrong-given-accepted is 0/7 versus 4/7,
  not divided by all eight queries. q7 is final-correct fallback, not accepted.
- Resource totals and every rendered per-query/tier ledger row, including
  cumulative calls, modeled USD and serial synthetic seconds. Accepted counts
  reconcile with seven non-fallback terminal ledgers in each regime.
- Rendered resource totals equal ledger sums: calls 51/33, synthetic serial
  latency 84/48 s, modeled cost 0.564/0.384 USD (not billed).

Four HTML-only mutations must fail the same checker: replacing same-wrong
cells with both-wrong, using eight as conditional denominator, dividing the
conditional rate by eight, and incrementing displayed total calls. HTML rates
are compared within half of the final displayed decimal (six decimal places).

This closes only the offline presentation evidence for week04 self-consistency
and cumulative-latency trade-offs. It establishes neither real-model quality,
independence/correlation, real latency, nor billing, and does not close live
cascade evaluation. Synthetic dispersed errors do not imply independence.
