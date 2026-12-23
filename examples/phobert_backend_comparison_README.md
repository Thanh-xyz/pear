# PhoBERT backend comparison — offline harness only

Run from the repository root:

```bash
.venv/bin/python -m examples.phobert_backend_comparison_offline
.venv/bin/python -m pytest tests/test_phobert_backend_comparison.py tests/test_phobert_router.py
```

The JSON contains a table and per-question probabilities/routes for three backend
names: `pytorch`, `pytorch_int8`, `onnx`. Each uses injected, deterministic fixture
logits through the existing `PhoBERTRouter`. No backend library, tokenizer,
checkpoint or network is needed. This is **not model inference**, not a simulator
evaluation and not evidence that the real backend implementations agree.

`compare_backends` takes exactly three callable `logits_fns`. They must return
finite `(batch_length, 3)` logits, in the received question order; provide pure,
repeatable callbacks since probability collection, routing and timing call them
separately. The fixture deliberately includes local, Flash and Pro-fallback routes.
All callbacks receive the same questions, preprocessing, fixed temperature 1 and
threshold (default 0.5). Routing remains the production cheapest-eligible policy;
thresholds are never tuned. The PyTorch-named injection is the reference. The table
reports maximum absolute probability deviation across all questions/heads and
number of changed routes, with explicit absolute tolerance (default `1e-8`).
`parity_pass` requires both probability agreement and no route change; a failure
is reported, not corrected or hidden.

## What latency means here

`measurement_kind=injected_logits` and `model_inference_measured=false` apply to
every run. `checkpoint_cpu_latency_ms=null` is unknown, not zero. Fields include
device, word_segment, max_length, configured batch_size, warmup, n, mean_ms,
p50_ms, p95_ms and `latency_unit=ms/question`. The harness reuses
`benchmark_latency_ms`: warmup calls precede the timer and are excluded from n;
n is the number of input questions. Percentiles use NumPy's default interpolation.
The timed batch size is always **1**; configured batch_size controls the separate
parity pass, so these numbers must not be presented as batched throughput.

The timer covers single-question router preprocessing, injected callback, sigmoid
and probability validation. It excludes construction, earlier output collection,
and warmup. No real tokenization, truncation, quantization, model forward or ONNX
execution occurs; max_length/device/backend are declared router settings, not proof
of backend execution. `word_segment=False` by default; enabling it requires an
explicit injected segmenter to avoid implicit optional dependencies. Wall-clock
values are host-dependent harness overhead, unsuitable for backend speed ranking.
Tests use an artificial clock for percentile/warmup accounting, not speed limits.

## Separate future checkpoint CPU protocol (not executed here)

Only after a separately authorized local checkpoint benchmark: record checkpoint,
tokenizer and ONNX hashes, export/quantization provenance, package versions,
CPU/OS/RAM, thread counts, runtime providers, power/load conditions and process
isolation. Freeze ordered corpus/hash, length distribution, segmentation/version,
max_length, batch size, temperature, threshold and repeat/warmup policy. Verify
the actual backend loaded, compare per-question outputs and route changes, and
report cold load separately from warm single-question latency and batched throughput.
Use repeated runs and their variability; quantization drift must be reviewed,
not masked by threshold adjustment. Harness-only results cannot certify the
week04 **30–80 ms** estimate or select an inference optimization. Real checkpoint
latency, accuracy and optimization benefit remain **unknown**.

No changes are made to the checkpoint loader (AP037), simulator parity example
(AP065), production router or routing labels.
