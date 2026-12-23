# AP151 — synthetic learned learning curve

Open `notebooks/68_train_size_learned_offline.ipynb` and Run All from a clean
kernel. This is the notebook interface to AP114's
`examples.train_size_learned_offline.run_example`, not a replacement classifier,
sampler, evaluator or AP145 feature experiment. Notebook 56 / AP099 remains an
unchanged RecordingRouter manifest-only demonstration.

Seed 42 selects 2/5/10/20 training groups (16/40/80/160 rows), fitting three
independent logistic heads at each 10/25/50/100% fraction. Every curve point uses
the same synthetic held-out 48 rows / 6 groups. Tables show actual membership
counts, both classes per head, ordered-input hashes, AUC/APGR and a bounded
probability preview; all 192 probability triples are saved. Head probabilities
are independent, not a softmax. No API, real labels, real split or production
threshold is accessed. Selected membership defaults to `not_reviewed`.

Artifacts go to timestamped subdirectories of
`data/processed/autopilot/20261222-sol2/artifacts/AP151/`, using
`src.reporting.new_report_run` for unique Vietnam-time run IDs. Each contains
`learned_ablation.json` (the helper's full synthetic fixture and strict-null
metrics), CSV tables, `observed.json`, `learning_curve.png`, `report.md` and
`artifact_manifest.json` (SHA-256 of each sibling artifact except itself).
The notebook displays counts/metrics and a preview, never the full fixture.
Repeated execution preserves prior runs. Tests override `ARTIFACT_ROOT`.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/68_train_size_learned_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_train_size_learned_notebook.py tests/test_train_size_learned_example.py
git diff --check
```

AUC is binary ROC AUC per correctness head. APGR uses the unchanged default
`eval.ablation` evaluator and its 0..1 step .05 threshold grid. Costs are
illustrative synthetic units, not provider prices. Undefined metrics stay JSON
`null`, appear as missing table entries and plot gaps, and are never filled with
zero. The curves are not constrained to be monotone. They demonstrate offline
learning/wiring only: **no real quality claim or label-budget recommendation**.
