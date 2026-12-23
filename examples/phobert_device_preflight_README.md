# PhoBERTRouter: device preflight (AP497)

Constructor `device` accepts a nonblank string only. Invalid values consistently
raise `ValueError("device must be a nonempty string (not whitespace-only)")`
before the CPU-only comparison or any lazy backend loading. This includes `None`,
booleans, numbers, containers, NumPy arrays (including scalar arrays), empty strings
and whitespace-only strings. No container truthiness or equality is evaluated.

- `pytorch`: nonblank strings pass through unchanged, without an allowlist or
  stripping. Examples include `cpu`, `cuda:0`, `mps`, `xpu:0`, `meta` and custom
  backend names. Acceptance here does **not** certify runtime support or hardware
  availability; those remain backend responsibilities. Even `" cpu "` is passed
  through as before, not silently repaired or newly rejected.
- `pytorch_int8` / `onnx`: only the exact string `cpu` is accepted, unchanged.
- Default remains `cpu`. Construction does not load or import a backend.
- Existing preprocessing and logits-hook checks retain their behavior and order;
  device validation assumes the other constructor arguments are valid.

Offline regression command (from repository root):

```bash
.venv/bin/python -m pytest tests/test_phobert_device_preflight.py tests/test_phobert_router.py tests/test_phobert_preprocessing_config.py tests/test_phobert_logits_hook_preflight.py
git diff --check
```

Tests block backend imports/loaders and spy on hooks. No checkpoint, network,
real latency benchmark or hardware validation is involved. Full week04 inference
acceptance still requires a checkpoint and separate real inference evidence.
