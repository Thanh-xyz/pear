# AP270 — offline embedding coordinate diagnostic

Open [Notebook 96](../notebooks/96_cache_embedding_drift_offline.ipynb) and Run All
with the repository virtualenv kernel, from repository root or `notebooks/`.
The notebook calls `examples.cache_embedding_drift_offline.run_example` exactly
once, under network denial. It imports the fixed AP209 inputs and never changes
cache logic, gold, theta or the pipeline.

The three scenarios are baseline, query-only +90° rotation and joint +90°
rotation. Semantic counts per scenario are respectively `(2,0,0)`, `(0,1,1)`,
`(2,0,0)` for correct entry / wrong entry / miss. Each denominator is two
semantic queries. Six exact controls are shown separately (two per scenario),
never included in semantic precision. Zero-hit precision is retained as null;
the unchanged fixture itself does not contain a zero-hit scenario.

The wrong-hit drill-down exposes oracle/returned entry IDs, query ID, match type,
cosine and numeric-guard rejection evidence. `select_observations` filters cached
pandas rows by scenario/query_id/outcome; unknown values give an empty frame with
the original schema. All returned frames are defensive copies. Editing the final
selector cell does not rerun lookup. Rerunning the whole notebook does.

Provenance hashes the predeclared fixture **before** helper execution and records
the helper source SHA-256 separately. Vectors are deterministic; no random seed
is required. Outputs remain `not_reviewed`, `synthetic=true`, and
`encoder_revision_validation_implemented=false`. Saved tables and PNG are checked
by clean-kernel tests. This is not human review or a real paraphrase benchmark.

**Operational warning:** identical dimensions, matching numbers and working exact
controls do not establish encoder coordinate compatibility. No production
revision guard, invalidation policy or pipeline integration is implemented.
Weeks 5–6 therefore retain those follow-up requirements.

Validation:

```sh
.venv/bin/python -m pytest tests/test_cache_embedding_drift_notebook.py tests/test_cache_embedding_drift_offline.py
git diff --check
```
