# AP136 — route-error impact notebook (synthetic only)

Open [notebook 64](../notebooks/64_route_error_impact_offline.ipynb).
It directly imports `eval.route_error_impact.summarize_route_error_impact`;
no routing classification, ratio or cost evaluator is copied into the UI.
The existing helper and packet/non-monotonic notebooks are unchanged.

## Reproduce locally (no API)

From repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/64_route_error_impact_offline.ipynb --inplace --ExecutePreprocessor.timeout=180
.venv/bin/python -m pytest tests/test_route_error_impact_notebook.py tests/test_route_error_impact.py -q
git diff --check
```

The self-contained fixture contains 14 invented rows with seed 136 and a
pinned canonical SHA-256. Every row defaults to `not_reviewed`; no real
val/test input is read. A changed fixture fails hash verification before
writing tables. The builder in the artifact directory is only for editing
the notebook, not required for Run All; intentional fixture revisions must
receive a new reviewed hash rather than bypassing verification.

Outputs are in
[`artifacts/AP136`](../data/processed/autopilot/20261222-sol2/artifacts/AP136/):
fixture JSON, full helper tables as JSON/CSV, two PNGs and manifest SHA-256
checksums (including helper hashes). Notebook output displays correctness
and cost by source, label and source×label. JSON `null`, pandas `None` and
CSV `unknown` are missing values, never invented zero observations.

## Denominators and interpretation

- Each partition represents all 14 rows: 12 valid routing pairs + 2 excluded.
- Under-route: 4 rows, selected outcome correct/wrong/unknown = 2/1/1.
  Correctness coverage is 3/4, not an accuracy estimate for real data.
- Over-route: 4 rows, 2 known / 2 missing price pairs; cost coverage 2/4.
  Known wasted subtotal USD 0.008; strict full total **unknown**.
  Signed known delta USD 0.006 is separate from nonnegative waste.
- Label 3: 2 rows, separate from under-route. Missing source is a bucket.
- First PNG shows outcome counts per route; second shows known/missing
  cost-pair counts per source. Both include units, denominators and legends.

**Under-route does not mean an incorrect answer.** Unknown correctness is not
wrong. Observed errors do not establish causal routing harm or escalation
benefit without controls. No real model quality/test conclusions or manual
review completion are claimed. Real review of **30 under-route / 20
over-route** remains open; this interface does not replace review packets.
