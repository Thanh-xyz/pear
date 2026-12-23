# AP175 — lazy initialization fault injection (offline)

Run from the repository root:

```bash
.venv/bin/python -m pytest -q tests/test_phobert_lazy_load_failures.py tests/test_phobert_router.py tests/test_phobert_inference_metamorphic.py tests/test_phobert_manifest_validation.py
```

The new suite has 14 parameterized cases. PyTorch and int8 each fail at
tokenizer loading, model loading, `to(cpu)`, and `eval()`. Int8 additionally
fails during quantization using both the `torch.ao` and legacy API paths.
ONNX fails at tokenizer loading, session creation, input discovery, and
empty input metadata.

Each case invokes the production lazy loader, checks that failure leaves
`is_loaded == False` and `_logits_fn is None`, disarms the fault, and retries
on the **same router**. Previously created resources are poisoned: reuse
would fail. Successful retry must use fresh resources and yield independent
probabilities `[0.5, 0.75, 0.25]`. A subsequent call keeps the fully published
callable without another load.

All optional ML imports are replaced with explicit fake modules; other
backend/client imports and the real notebook checkpoint loader are blocked.
Socket connect, connect_ex, create_connection and DNS are blocked. Every fake
`from_pretrained` enforces `local_files_only=True`. There are no optional-package
skips or model downloads. The ONNX file is a dummy marker, not a real graph.

The production loader already publishes its callable only after successful
backend initialization; this task adds regression coverage, not a refactor.
This supports the lazy-initialization portion of week04:26 only. Real CPU
inference, checkpoint/tokenizer export, actual int8/ONNX compatibility, and
model latency remain unverified. No AP131 batch-order/inference-error or
AP159 manifest-schema work is repeated. Timing and model cost are unknown.
