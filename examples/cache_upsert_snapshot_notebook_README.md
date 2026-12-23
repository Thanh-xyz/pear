# AP706 — Offline upsert/snapshot walkthrough

Run from repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/cache_upsert_snapshot_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_cache_upsert_snapshot_notebook.py tests/test_cache_upsert.py tests/test_cache_payload_validation.py -q
```

[Notebook](../notebooks/cache_upsert_snapshot_offline.ipynb) imports the
[view helper](../notebooks/cache_upsert_snapshot_view.py), which imports the real
`src.cache.SemanticCache`. No production rule, threshold, gold or dataset changes.
Vectors are explicit orthogonal 3D fixtures (seed identifier 706, no randomness).
The default threshold is retained, not selected/calibrated. Network access is
guarded at socket/HTTP boundaries; no encoder is loaded. Review status is
`not_reviewed`; synthetic labels are not reviewed real-world examples.

## What is checked

- 11 ledger rows: insert seed/control, pre-replacement exact/old/new regions,
  replacement, post-replacement exact/old/new regions, control exact/semantic.
  Counts are active entries, not hits or findings; 2 entries after control insertion.
- Three failed replacements: dimension validation, encoder exception, staged
  allocation exception. Full value snapshots of entries, exact index, matrix and
  corresponding matrix entries are compared, plus observable payloads.
- One deterministic reader/writer schedule: `get` takes its snapshot then enters
  a blocking encoder; writer waits on Event, replaces, releases reader. Every
  Event wait and future result has a 10-second timeout. No sleep-based ordering.
  The old reader returns an internally consistent old payload; lookups started
  after publish see new exact/semantic payload and miss the obsolete direction.

Snapshot consistency is not semantic cache correctness: orthogonal synthetic
vectors do not establish paraphrase quality, mathematical equivalence, a good
theta or latency. One scheduled interleaving is not proof of every interleaving,
linearizability or single-flight behavior. The cache intentionally permits
in-flight readers to finish on their retained snapshot.

Saved output includes small pandas tables and machine-readable `AP706_EVIDENCE`
with fixture/source SHA-256. Regression reads this actual output, checks expected
IDs/content/tier/metadata/embedding/counts, then compares a fresh guarded replay.
No object identity is used as the sole evidence. No chart is needed for these
categorical ledgers. Source hash changes deliberately invalidate the regression
until the notebook is rerun and reviewed. The notebook writes no dataset or report
files during Run All.
