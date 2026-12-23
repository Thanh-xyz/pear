# AP138 notebook 65 — SYNTHETIC ONLY

`notebooks/65_consensus_correctness_offline.ipynb` imports AP127's
`analyze_self_consistency_outcomes` unchanged. It uses only fixed in-memory
generator schedules, not model clients or the collection job. Independent
observations explicitly declare final answer, final tier and bool/null correctness.
No gold, dataset or live API is read. Seed 138; no stochastic sampling occurs.

Seven traces include correct and wrong local consensus, correct Flash consensus,
Pro fallback, a matched null observation, an unmatched trace, plus another scope
with k=2. An orphan observation demonstrates the other unmatched side.
Totals: 6 matched / 7 traces, 5 known / 7, 1 wrong / 4 known consensus (25%),
6 consensus overall. Orphan correctness is not counted. Same ID in different scopes
stays separate. A scope must identify the exact upstream run/data/configuration;
synthetic declarations are not authenticated real judgments.

Tables retain scope/split/k/min_votes/final tier, numerator/denominator, matched
and known coverage. Synthetic cumulative metadata includes earlier tiers.
29 calls: 26 latency-known and 26 cost-known, 3 unknown each. Known subtotals
13 s and 0.26 synthetic USD are **not** full totals (unknown). The chart does not
plot missing error as zero. Nothing measures network wall-clock or billing.

Edit `SCOPE_FILTER` and `TIER_FILTER` in the tables cell. `filter_rows` uses cached
rows and returns a copy; filters do not change original helper aggregates or call
a generator/client. Selected rows default to `not_reviewed`.

Run from repository root:

```sh
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/65_consensus_correctness_offline.ipynb --output 65_consensus_correctness_offline.ipynb --output-dir notebooks --ExecutePreprocessor.timeout=180
.venv/bin/python -m pytest tests/test_consensus_correctness_notebook.py tests/test_self_consistency_outcomes.py
```

Execution uses `new_report_run` with an AP138-private root, preserving timestamped
reports, PNG caption/units, fixture, helper outputs, tables and SHA-256 manifest
under `data/processed/autopilot/20261222-sol2/artifacts/AP138/runs/`.
`fixture_canonical_sha256` hashes the canonical JSON string before the file's final
newline; `files_sha256` hashes the actual bytes. No shared report index is edited.

Only week04's offline interface/analysis is covered. Real val/sample-200 accuracy,
policy comparison and measured cumulative latency remain open. Agreement is not
accuracy; no performance conclusion follows from these hand-selected examples.
