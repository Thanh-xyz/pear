# AP395 — AP340 group-concentration notebook

Open [`benchmark_group_concentration_offline.ipynb`](../notebooks/benchmark_group_concentration_offline.ipynb).
It imports the unchanged [AP340 harness](benchmark_group_concentration_offline.py)
and its existing 27-ordered-draw reference, rather than reimplementing bootstrap.
All fixtures are constructed in memory; no API, real dataset, gold or split is used.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/benchmark_group_concentration_offline.ipynb
.venv/bin/python -m pytest tests/test_benchmark_group_concentration_notebook.py tests/test_benchmark_group_concentration_offline.py
git diff --check
```

Run All starts a clean Python kernel; launch from repo root or `notebooks/`.
Outputs stay inline: provenance (seed 340, 4096 MC draws, source/fixture SHA-256),
fixed schedule, size/concentration table, six metric/scenario rows and one four-panel
figure. No dataset dump or extra output directory is needed. Examples are `not_reviewed`.

## What to inspect

- Sizes gain/neutral/loss: 4/4/4, 8/2/2, 16/2/2; IDs 12/12/20;
  groups 3/3/3. Largest shares 1/3, 2/3, 0.8; HHI 1/3, 0.5, 0.66.
  HHI is descriptive, **not effective independent sample size**.
- ID-weighted right-minus-left point delta: accuracy 0, 0.5, 0.7 fraction;
  cost 0, 0.0625, 0.0875 USD/ID. The group schedule is fixed, so this is a
  weight/estimand change, not improvement in group outcomes or a pure CI-width study.
- Top panels separate observed points and production MC CI95. Bottom panels show
  exact resampling probability mass (count/27), not a fabricated MC histogram.
  All ordered draws preserve multiplicity and sample three whole groups.
- The table separates finite-list linear quantiles, exact-law inverse-CDF percentiles
  and production MC linear quantiles. Do not force the first two to coincide.
  Exact endpoints stay ±1 accuracy fraction and ±0.125 USD/ID: each extreme has
  mass 1/27 > 2.5%. Interior masses and resampling SD/mean can still change.
- Existing AP340 tests independently verify all 27 ratios and inject those draws
  into production. New tests execute notebook cells under the shared offline guard,
  check presentation numbers, reference quantiles, hashes and plot labels/legends.

Only offline evidence for week06:53 / traceability for week07:51 is supplied.
Three nominal groups do not establish independence or population CI coverage.
No held-out CI checkbox should be ticked; the real test-once run (week06:49) remains
outside scope. See the [AP340 design and limitations](benchmark_group_concentration_README.md).
