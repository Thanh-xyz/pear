# AP247 — synthetic offline Pareto witness explorer

Open `notebooks/77_pareto_witnesses_offline.ipynb` and Run All with the repository
environment. No data downloads, model calls or credentials are needed.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/77_pareto_witnesses_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_pareto_witnesses_notebook.py
```

The notebook imports the existing comparison and Pareto APIs unchanged. Nine
declared same-scope synthetic points give four frontier points, three dominated
points, two unavailable points and eight directed witness edges. R0 and R1 tie
exactly, and R2 has four witnesses, including dominated R7 and R8. Cost units are
modeled non-billed USD for 20 synthetic IDs; accuracy is a strict fraction over
the same 20 IDs. These are explanatory fixtures, not measured real-val results.

Router multi-selection only filters precomputed full-scope tables. A separate
point dropdown inspects every witness, even if its router is hidden. Without
ipywidgets, saved tables and callable `router_view`, `frontier_view` and
`inspect_witnesses` remain available. Frontend widget rendering requires manual
QA in a compatible notebook UI; headless execution does not certify that UI.

Missing metrics remain unavailable and are not drawn at zero. Exact ties overlap
on the plot and are explicitly grouped in annotations. A true supplied zero
cost is drawn. The helper rejects incompatible scope hashes and cost bases, but
cannot verify that declared provenance is truthful. Frontier membership is not
a significance test, deployment recommendation or unseen-router optimality claim.

Each run records seed 247 (no sampling), fixture/config/scope/helper SHA-256,
all witness edges, separate unavailable reasons, PNG and a hash manifest under
`data/processed/autopilot/20261222-sol2/artifacts/AP247/<run-id>/`.
`latest.json` points to that run. Report naming uses `src.reporting.new_report_run`
without writing shared documentation or tracking files. Fixtures default to
`not_reviewed`; no gold, split, audit rules or existing notebooks are modified.
