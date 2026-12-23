# AP259 — AP216 fixed-membership fit-seed notebook

[Notebook 85](../notebooks/85_feature_fit_seed_stability_offline.ipynb) is the
offline visualization/preparation for [week07 feature ablation, line 25](../docs/templates/weeks/week07.md#L25),
with figure/table requirements at [lines 51–52](../docs/templates/weeks/week07.md#L51).
It does **not** close the real-data checklist or constitute held-out acceptance.

## Reproduce

Use the repository `.venv` kernel. Open the notebook from the repo root or
`notebooks/`, restart the kernel, then Run All. Outputs are stored **only in the
notebook**; there is no `write_artifacts` call or alternate AP216 output location.
The notebook calls [the unchanged AP216 helper](feature_fit_seed_stability_offline.py)
once, with its locked default fixture, seeds `(11, 23, 37, 53, 71)` and all three
configurations. No network, model API, data download or label collection is needed.

```bash
.venv/bin/python -m pytest tests/test_feature_fit_seed_stability_notebook.py tests/test_feature_fit_seed_stability_offline.py -q
git diff --check
```

The notebook tests execute a fresh kernel, require saved HTML tables and a PNG,
compare all metric/delta tables to the helper, verify actual fit-input/membership
hashes, train IDs and eval prediction membership across all seed/config cells,
check paired deltas and plotted units, and instrument fitting to prove filters
neither refit nor mutate cached results. The existing helper artifact test writes
only to pytest `tmp_path`. See [AP259 execution evidence](../data/processed/autopilot/20261222-sol2/artifacts/AP259/report.md).

## Read the outputs

- **Fixed membership:** 24 train and 12 evaluation rows; fixture and global/split
  membership SHA-256 hashes are displayed without dumping questions or arrays.
- **15 fitted cells:** five pre-locked fit seeds × three feature configurations.
  Compact actual-fit manifest includes parameters, feature dimensions, fit count,
  input hashes, evaluation-feature hashes and common membership hash.
- **15 metrics / 10 paired deltas:** accuracy is a fraction of the same 12 eval
  rows; deltas subtract embedding-only within the same seed and membership.
  The two-panel PNG uses accuracy (%) and paired delta (percentage points),
  explicit categorical seed axes, legends and a denominator in its caption.
- **Cached filter:** edit `selected_seed` / `selected_config` and rerun only the
  last code cell. `None` shows all; unknown values return an empty independent
  copy. The initial selection is fixed, not chosen by metric performance.
- **Fit seed ≠ membership seed:** unlike AP227's train-group-selection seed,
  these seeds change a stochastic fitted head while holding all rows fixed.
  AP145's grouped paired-delta notebook addresses a different experiment.

## Limits

Everything is **synthetic**, including embeddings. Five fit seeds are **not
independent population samples**. Min/max and mean across seeds describe this
fixed-fixture sensitivity, not a confidence interval or proof of generalization.
The source-augmented configuration is `source_variant_diagnostic_only=true`:
train-only source vocabulary does not eliminate fixture shortcuts or establish
robustness to source shift. Real, leakage-controlled embedding/manual/source
ablation remains pending. Cost and usage are null, not zero; review status is
`not_reviewed`. No gold, split, helper, shared templates or pinned job is changed.
