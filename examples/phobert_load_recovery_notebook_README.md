# AP695 — synthetic load/recovery notebook

Open `notebooks/phobert_load_recovery_offline.ipynb` and Run All using the repo
`.venv` kernel. The notebook imports its scoped fake instrumentation from
`notebooks/phobert_load_recovery_view.py`; actual loading, sigmoid scores and tier
dispatch are always production `PhoBERTRouter`/`Router` logic.

Four schedules: tokenizer load error, model eval initialization error, ONNX
session creation error, and a contrasting inference error. Each fault is removed
and the same router instance recovers. Partial initialization resources are
poisoned, while an inference failure keeps its already-published backend. Fresh
instance controls compare recovered scores and production zero-based tier at
threshold 0.7. All examples are synthetic and `not_reviewed`.

The complete ordered event ledger counts constructor attempts separately from
created resources, uses, inference attempts, failures and retries. Counts have
units events/resources, not milliseconds. Each call has one synthetic question;
repeated route calls perform their own inference. No timing is measured.

```bash
.venv/bin/python -m pytest tests/test_phobert_load_recovery_notebook.py tests/test_phobert_lazy_load_failures.py -q
```

Tests execute a fresh kernel, parse actual HTML tables and check module/import,
socket and checkpoint-loader patch restoration, including unexpected exception
exit. Optional ML packages are replaced, network access and the real custom
checkpoint loader are blocked. No installation or download is required. The
ONNX marker is not a graph. This supports only the offline reliability portion
of week04:26: real CPU inference/latency, checkpoint/tokenizer export, int8/ONNX
compatibility, simulator acceptance and R4 completion remain unverified.
