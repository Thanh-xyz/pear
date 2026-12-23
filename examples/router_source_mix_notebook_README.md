# AP274 — source-mix notebook

Open [`../notebooks/router_source_mix_offline.ipynb`](../notebooks/router_source_mix_offline.ipynb)
and Run All from the repo root or `notebooks/` with the repo virtualenv kernel.
No model/API/data download is required. AP195's `make_fixture()` and
`run_example()` are reused without changing normalization or diagnostic logic.

The saved notebook contains provenance, 46 shared synthetic IDs / 92 router
observations, six source/router count rows, 18 raw/normalized weight rows,
eight aggregate rows and one figure with four panels. Each router has 40 valid
pairs and six excluded unknown rows. All cases remain `not_reviewed`.

Within-source under/over-route proportions use valid routing pairs; standardized
aggregates use assumed source probability mass. The pooled baseline uses the
observed synthetic composition, not equal source mass. A_heavy and B_heavy
reverse the under-route ranking without changing a single within-source rate.
Source weights are hypothetical sensitivity settings, not deployment estimates;
routing mismatches are not measured correctness loss or monetary cost.
Missing positive-weight support remains not-computable/null in the helper.
The deterministic fixture needs no seed; its SHA-256 is saved with the exact
serialization contract in the notebook. Individual fixture rows are not dumped.

Validate with:

```sh
.venv/bin/python -m pytest tests/test_router_source_mix_notebook.py tests/test_router_source_mix_sensitivity_offline.py -q
git diff --check
```

Tests include clean-kernel execution, saved rich outputs, network-denied execution
from `notebooks/`, exact helper parity, invariant source rates and plotted bar
values/units/denominators. This closes the offline interpretation tool only;
week07 real-test evaluation, deployment composition and human review stay open.
