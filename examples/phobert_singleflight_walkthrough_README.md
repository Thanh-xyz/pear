# AP709 — single-flight notebook offline

Open [the notebook](../notebooks/phobert_singleflight_walkthrough_offline.ipynb).
The [view helper](../notebooks/phobert_singleflight_walkthrough_view.py) calls the real
`PhoBERTRouter.predict_proba`, replacing only backend loaders/logits. It imports
production routing logic rather than implementing its locking or probability policy.

Three backend selectors × three schedules give 9 summary rows, 24 callers,
21 successful caller outputs and 3 scheduled initialization errors. Each shared
instance has three contenders; only one successful initialization is permitted.
Failure is not cached: a waiting caller retries with flight 2. Waiter identity is
not assumed. Two independent instances cross a Barrier inside their loaders,
demonstrating that they do not share an initialization lock.

Event/Barrier waits and lock acquisition use 10-second deadlock guards, not
latency bounds; no sleep constructs a schedule. All threads are joined in
`finally`. Heavy imports, real loader fallbacks and network calls are blocked.
The ledger, question-specific results and summary appear both as HTML tables
and JSON MIME output; tests parse saved executed outputs and reconcile all three.
`flight=0` means unassigned, not a backend invocation. Synthetic examples retain
`not_reviewed`; there is no random sampling (seed not applicable).

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/phobert_singleflight_walkthrough_offline.ipynb
.venv/bin/python -m pytest tests/test_phobert_singleflight_walkthrough_notebook.py tests/test_phobert_concurrent_load.py -q
.venv/bin/python -m py_compile notebooks/phobert_singleflight_walkthrough_view.py
git diff --check
```

Closes only the offline notebook evidence subsection of week04:26 CPU inference
lifecycle contention. Does **not** close actual checkpoint loading, ONNX graph
execution, int8 correctness, latency, memory, model quality, backend inference
thread-safety, or the separate simulator acceptance in week04:27. These remain
unknown/unverified. No production change or real model/API call is made.
The initialization contract comes from
[AP336 tests](../tests/test_phobert_concurrent_load.py); this is distinct from
[AP695 sequential recovery](../notebooks/phobert_load_recovery_offline.ipynb).
