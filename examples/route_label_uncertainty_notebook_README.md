# AP391 — interface offline pour AP334

Notebook: [route_label_uncertainty_offline.ipynb](../notebooks/route_label_uncertainty_offline.ipynb).
Uses the existing `synthetic_fixture`, `run_example` and `routing_label_bounds` unchanged.
No dataset, packet, reference label or review decision is read or written.

Run from repository root with existing dependencies (do not install silently):

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/route_label_uncertainty_offline.ipynb
.venv/bin/python -m pytest tests/test_route_label_uncertainty_notebook.py tests/test_route_label_uncertainty_offline.py -q
git diff --check
```

The first cell records fixture/source SHA-256, deterministic seed `null`,
`not_reviewed`, unknown usage/cost, and blocks socket network access for the kernel.
Restart that kernel before unrelated online work. The notebook writes no artifacts
implicitly; nbconvert explicitly saves checked outputs.

Tables retain per-ID predictions and acceptable sets, separate exact/under/over/
unsolvable counts and rates, fixed `all_valid_pairs=3`, and `solvable_pairs=[2,3]`.
Rates are fractions over all valid pairs, never ratios of separate solvable bounds.
Missing input is rejected, not recoded as unsolvable. Heatmaps share count scale
0–3, predicted-tier rows and true-label columns, including label 3.

Sharp bounds assume independent Cartesian-product choices, not coupled adjudication.
Each cell endpoint is attainable separately, but all endpoints need not be
simultaneously attainable. They are not CI and not two gold configurations.
Tests exhaust all 8 fixture assignments, check plotted arrays and tables against
an independent oracle, and check all 12 singleton pairs against the shared
deterministic confusion matrix. Held-out evaluation, source rates on real data,
and human review of 30/20 cases remain open.
