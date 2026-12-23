# AP476 — independent correctness scores (offline only)

Run from the repository root:

```sh
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/phobert_independent_scores_offline.ipynb
.venv/bin/python -m pytest tests/test_phobert_independent_scores_notebook.py
```

The notebook imports `notebooks/phobert_independent_scores_view.py`, which invokes
production `PhoBERTRouter.predict_proba` and inherited `Router.route` with a
deterministic `logits_fn`. No checkpoint, tokenizer, API or val/test data is used.
All three selected IDs are **synthetic**, **not_reviewed**; they are not a quality
sample. Seed 476 is recorded; no randomness is needed. Full fixture and source
SHA-256 hashes are displayed in notebook output.

The threshold **0.8** is explicitly illustrative, temperature is 1.0, and production
configuration/thresholds are unchanged. Three sigmoid scores estimate per-tier
correctness independently: all can be high or all low; their sum need not be 1.
Production dispatch chooses the first eligible tier, otherwise Pro (fallback,
not a claim that Pro is correct). The unchanged-score replay is a positive control.
The intentionally wrong softmax of logits uses the same production dispatch and
threshold, isolating the normalization error: all-high changes local→Pro and
Flash-high changes Flash→Pro; all-low remains Pro despite different scores.

The helper supports ID filtering via `select_rows`. The figure uses independent
scores with a zero-origin probability axis and explicitly labels n=3. A scalar
`math.exp` sigmoid is the independent numeric oracle. Network entrypoints are
blocked during the demonstration and during unit tests; the notebook also runs
inside that guard. These guards are regression checks, not an OS sandbox.

This closes only synthetic offline contract evidence for week04. Real CPU
checkpoint latency, simulator accuracy and R2/R3 comparison remain **unknown**.
Do not tick the real PhoBERT acceptance checkboxes based on this notebook.
