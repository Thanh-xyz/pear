# AP675 — fresh-kernel lookup latency evidence

From the repository root (existing `.venv`; no API/model/download needed):

```bash
AP675_ARTIFACT_DIR=data/processed/autopilot/20261222-sol2/artifacts/AP675 \
  .venv/bin/python -m pytest tests/test_cache_lookup_scaling_offline.py \
  tests/test_cache_lookup_scaling_notebook.py \
  tests/test_cache_lookup_scaling_rendered_tables.py -q
git diff --check
```

Each invocation creates a separate `kernel-*` directory; omit the environment
variable to keep test output in pytest's temporary directory. The rendered test
clears saved outputs and executes every source cell via nbclient in a new
ipykernel with Python socket connections blocked. A diagnostic export-only cell
captures raw request samples, provenance and actual Matplotlib artist coordinates
from that same kernel. `executed.ipynb`, `samples-artists.json`, `measured.html`,
`control.html` and `figure-0.png` preserve the evidence; inspect the PNG too.
The source notebook and benchmark/cache implementations are unchanged.

The HTML parser checks all nine size/query groups, 30 measured samples per group,
three warmups (not in samples), linear p50/p95 and six-decimal display rounding.
The fake-clock table is checked separately: four samples [1,2,3,4] ms, p50 2.5,
p95 3.85. Its samples are never presented as measured local latency. Three panels
are checked against the same run's measured HTML, including x entries, y ms,
labels and legends. Negative controls change a displayed p95 or swap query labels
and must be rejected. No monotonic-scaling or machine-dependent speed gate exists.

This times public `SemanticCache.get` locally, lookup-only, including its internal
bookkeeping, with precomputed synthetic embeddings and a forbidden encoder.
It excludes fixture construction, insertion, warmup, correctness checks,
inference, network and encoder work. It does **not** replace a deployment hit/miss
benchmark, establish an end-to-end SLA or <50 ms target, prove asymptotic scaling,
or close the complete real-workload week05/week07/week08 checklists. Hashes and
seed reproduce inputs, not timings; do not compare timings from independent runs
as expected values. Self-selected synthetic examples remain `not_reviewed`.
