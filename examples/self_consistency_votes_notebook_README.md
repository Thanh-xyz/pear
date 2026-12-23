# AP157: self-consistency votes UI (offline)

Open `notebooks/70_self_consistency_votes_offline.ipynb` and Run All with the repo
kernel. CLI equivalent:

```
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/70_self_consistency_votes_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_self_consistency_votes_notebook.py tests/test_self_consistency_diagnostics.py -q
```

Five ordered fake-client runs cover local acceptance, Flash escalation, Pro
fallback without consensus, empty votes/missing telemetry, and custom k/min_votes.
Seed 157 is recorded but no RNG is used. No credentials or network are needed.
The companion presentation module imports both diagnostics APIs; it implements
neither majority voting nor telemetry sums. It never changes router/evaluator.

Edit `selected_run` and `selected_tier` (None = all) for detached filtered records.
Nested vote dictionaries can be edited without changing the fixture or table.
Telemetry is shown per invoked tier and cumulatively **within each run**. The
chart shows each run/tier separately, so no ambiguous cross-run denominator is
introduced. Missing metadata is JSON null, not zero; cost known subtotals and
unknown call counts are separate. Entirely unknown bars have no numeric height.
`?=u/n` labels mean missing cost observations / calls in that tier.

Fresh timestamped audit artifacts are allocated with `new_report_run`: strict
JSON fixture/traces/diagnostics/tiers/metadata, CSV, PNG, report and SHA256 manifest.
The fixed task evidence lives in
`data/processed/autopilot/20261222-sol2/artifacts/AP157/report.md`.
All samples are `not_reviewed`. Consensus is not mathematical correctness;
synthetic metadata is neither verified billing nor measured transport latency.
This notebook does not measure model quality and does not duplicate AP138's
consensus-versus-correctness analysis.
