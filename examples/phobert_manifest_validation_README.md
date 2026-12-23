# Strict offline checkpoint manifest JSON (AP159)

The existing [checkpoint export contract](phobert_checkpoint_README.md) is
unchanged. `phobert_checkpoint.json` must contain one JSON object. The loader
rejects arrays, null, strings, numbers and booleans with a contextual `ValueError`.
It also rejects duplicate keys at every object depth (including identical
values), and the non-standard JSON literals `NaN`, `Infinity`, `-Infinity`.
Syntax errors identify the manifest path and retain the original exception cause.

Validation precedes optional backend imports through both the direct checkpoint
loader and the router's custom PyTorch checkpoint path. Invalid custom manifests
do not fall back to another model loader. The ordinary HF/ONNX contracts are
unchanged. Local absolute and relative paths remain supported; valid checkpoints
still use CPU, `weights_only=True`, and HF `local_files_only=True`.

Run offline:

```sh
.venv/bin/python -m pytest tests/test_phobert_manifest_validation.py tests/test_phobert_checkpoint.py tests/test_phobert_router.py -q
```

Malformed-input tests forbid torch/transformers imports and socket connections;
mocked valid-input tests check absolute/relative paths and deserialization flags.
Existing real-torch fake-backbone tests explicitly skip when torch is absent.
These checks do not validate a production checkpoint, held-out quality, or model
acceptance for week04. No model download or live API call is required.
