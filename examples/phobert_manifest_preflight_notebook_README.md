# Manifest preflight — synthetic OFFLINE walkthrough (AP699)

Open [the executed notebook](../notebooks/phobert_manifest_preflight_offline.ipynb).
Its [view helper](../notebooks/phobert_manifest_preflight_view.py) calls the
[production loader](../src/routers/phobert_checkpoint.py), not a copied validator.
No torch/transformers installation, downloads, model API or real checkpoint needed.

Twelve isolated TemporaryDirectory fixtures cover duplicate JSON keys, NaN,
non-object root, architecture/order errors, each missing local resource, three
compound failures demonstrating precedence, and one valid-metadata control.
Placeholder bytes are explicitly NOT a checkpoint. Both empty asset directories
and those bytes only satisfy filesystem preconditions; they are not HF assets.

Observed order: strict JSON → architecture → local/flash/pro label order →
checkpoint file → backbone directory → tokenizer directory → backend import.
The control raises BackendImportSentinel at the torch import boundary. This is
reachability only, NOT load/inference success, tensor roundtrip, or AP695 lazy-load
recovery. Exception class/message, intercepted import count, delegated backend
count and blocked-network count are shown per case. The guard never delegates a
backend import; thus no torch.load/from_pretrained can run. Counters measure this
guarded execution only, not unrestricted loader behavior or a general sandbox.

Fixture integrity hashes cover directory entries and file bytes before/after
each production call. Paths in messages are normalized to `<fixture>` for stable
output regression. No random sampling (seed marker 0); review is `not_reviewed`.
The notebook uses tables only (0 figures); denominator is 12 fixtures, not dataset
rows or checkpoints. Eleven invalid cases must have zero import attempts; the
control has one intercepted attempt and zero delegated backend calls.

```sh
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/phobert_manifest_preflight_offline.ipynb --inplace --ExecutePreprocessor.timeout=180
.venv/bin/python -m pytest tests/test_phobert_manifest_preflight_notebook.py tests/test_phobert_manifest_validation.py -q
```

Tests compare actual persisted notebook records with fresh production calls and
assert exception precedence, counters and fixture hash equality. Existing strict
JSON tests remain unchanged. See [the export contract](phobert_checkpoint_README.md)
and [strict manifest notes](phobert_manifest_validation_README.md).
No claim that traversal/symlinks are universally blocked. Real Kaggle checkpoint
compatibility, CPU latency, simulator and held-out quality remain unverified.
