# AP272 — PhoBERT latency units, offline only

Open [`phobert_latency_units_offline.ipynb`](../notebooks/phobert_latency_units_offline.ipynb)
with the repo `.venv` Python kernel and Run All. Both repo root and `notebooks/`
working directories are supported. No model files, credentials, network, downloads,
or API calls are needed. The cold fixture is an empty `TemporaryDirectory` created
inside the kernel, never `models/`. Network calls and heavy model-library imports
are guarded while the two harnesses run.

The notebook calls `run_example` directly from
[`phobert_cold_start_offline.py`](phobert_cold_start_offline.py) and
[`phobert_batch_accounting_offline.py`](phobert_batch_accounting_offline.py).
No helper or router measurement logic is copied or changed.

## Read the units

- Cold first request: **120 ms loader + 17 ms first inference = 137 synthetic ms**.
- Warmup: 0 or 2 excluded one-question requests (empty total 0, or 11+9=20 ms).
  Even warmup=0 benchmarks an already loaded instance after its first request.
- Steady state: 5 one-question observations, mean 10, p50 10, p95 13.6 synthetic
  ms/request. Reuse mean: 9 ms across 3 requests. Loader/warmup are excluded.
- Batch: one invocation with **5 questions** at internal batch sizes 1/2/4.
  Whole invocation elapsed: **40/28/22 ms**; amortized **8/5.6/4.4 ms/question**;
  throughput **125/178.571…/227.272… questions/second**.
  Internal dispatch counts are 5/3/2, not three different dataset sizes.
- Amortized ms/question is not individual request latency. Batch request latency
  observations and quantiles remain **null**. The two independent synthetic
  schedules must not be combined into an end-to-end checkpoint measurement.

The notebook saves three tables, provenance output and one four-panel figure.
Each panel has separate units, labeled denominators, legend and a zero baseline.
Fixture, schedule and helper SHA-256 hashes are displayed; seed is null because
the schedules are deterministic, with no random sampling. Review is `not_reviewed`.

## Reproduce / acceptance boundary

```bash
.venv/bin/python -m pytest tests/test_phobert_latency_units_notebook.py tests/test_phobert_cold_start_offline.py tests/test_phobert_batch_accounting_offline.py -q
git diff --check
```

The new test runs a fresh NotebookClient kernel and checks saved outputs, helper
parity, direct invocation, decomposition, null semantics, hashes and plot units.
To refresh saved notebook outputs, execute the notebook with NotebookClient using
the `.venv` kernel and write the executed notebook with `nbformat.write`.

Only the **offline measurement-unit demonstration** of week04:26 is covered.
`synthetic_only=true`, `model_inference_measured=false`,
`checkpoint_cpu_latency_ms=null`, and monetary cost remains null.
No real CPU inference, checkpoint loading, queueing or preprocessing was measured;
unscheduled overhead is not measured zero cost. There is no claim of checkpoint
speedup, attainment of the 30–80 ms target, or completion of the CPU benchmark.
