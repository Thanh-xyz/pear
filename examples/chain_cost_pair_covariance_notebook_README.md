# AP564 — notebook for the AP541 paired-cost covariance witness

Open [the notebook](../notebooks/chain_cost_pair_covariance_offline.ipynb).
It imports `fixed_fixture`, `analyze_panel` and `run_example` from the unchanged
[AP541 harness](chain_cost_pair_covariance_offline.py); no new bootstrap or evaluator.
See [the harness definitions](chain_cost_pair_covariance_README.md).

From repository root, offline, using the repo environment:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/chain_cost_pair_covariance_offline.ipynb
.venv/bin/python -m pytest tests/test_chain_cost_pair_covariance_notebook.py tests/test_chain_cost_pair_covariance_offline.py -q
git diff --check
```

The notebook resolves imports from root or `notebooks/`. It saves provenance
(fixture/source SHA-256, seed 541, 2,000 bootstrap draws), an eight-family manifest,
four-row marginal table, variance/covariance reconciliation and percentile-CI table.
Two figures show question-level pairings and mean-delta CIs. Two variants per
The setup explicitly selects the Jupyter inline Matplotlib backend so both
`plt.show()` calls persist PNG outputs even when the environment defaults to Agg.
family overlap in the scatter. Resample **8 whole families, not 16 independent IDs**.
Cost units are hypothetical synthetic USD/question; variance/covariance use
synthetic USD². Review status is `not_reviewed`.

Each panel preserves the cost multiset and mean delta 0. Paired variance changes
from 16/15 to 22.4 (21×); exact conditional bootstrap-mean variance changes from
0.125 to 2.625 (21×). These are distinct variance quantities. CI widths are
supplementary fixed-seed evidence, not the algebraic proof. Tests execute from a
fresh kernel, inspect numerical assertions/tables/figure semantics and saved
outputs, never image-byte equality.

This supports the week05:39–44 explanation of uncertainty, **not** official
C0/C1/C2/C2-mix measurement or a cheaper-C2-mix claim. Accuracy, latency,
Verify rounds and C0/C1 costs remain unknown. No network, live API, real labels,
price changes or official checkbox closure. Unlike AP517, the estimand is the
mean paired delta, not either p95 statistic. Do not reassign real question IDs.
