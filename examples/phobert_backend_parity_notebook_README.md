# AP152 — injected PhoBERT backend parity notebook

Run from repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/69_phobert_backend_parity_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_phobert_backend_parity_notebook.py tests/test_phobert_backend_comparison.py
```

Notebook 69 delegates sigmoid, routing, tolerance and threshold behavior to
AP071's `compare_backends` and current `fixture_logits`; it changes no core code.
Baseline plus a deliberately near-threshold fixture show per-ID logits,
probabilities, absolute errors and agreement against the PyTorch-labelled callback.
IDs are synthetic and `not_reviewed`; routes are not correctness labels.

**All latency tables/plots are synthetic/injected clock fixtures, ms/question.**
They are not actual PyTorch, int8 or ONNX inference times and establish no speedup.
The backend labels never activate those runtimes. No network/model downloads.
The fixed clock is patched only around helper invocation and restored afterwards.

Each clean run creates a unique timestamped directory under
`data/processed/autopilot/20261222-sol2/artifacts/AP152/`, using
`src.reporting.new_report_run` for its run ID. It saves two CSV tables, a PNG,
`observed.json` (source/fixture hashes), `report.md` and an artifact SHA-256 manifest.
The manifest covers all other artifact files, not itself. Existing runs are retained.
Tests can override `ARTIFACT_ROOT` without changing notebook code.

Official checkpoint inference, real CPU latency, real backend parity and R2/R3
simulator evaluation remain pending. Kaggle smoke remains diagnostic only.
