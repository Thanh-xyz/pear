# AP475 — Unicode signs, offline notebook

From repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cache_unicode_signs_offline.ipynb
.venv/bin/python -m pytest tests/test_cache_unicode_minus_guard.py tests/test_cache_unicode_signs_notebook.py
git diff --check
```

Open [the executed notebook](../notebooks/cache_unicode_signs_offline.ipynb).
Its [presentation harness](../notebooks/cache_unicode_signs_view.py) imports
`SemanticCache` and `extract_number_signature` from the unchanged `src/cache.py`.
It uses a fixed local encoder, one entry per fresh cache, 18 authored cases ×
2 guard settings = 36 lookups. Seed is null (no randomness); fixture, harness,
and cache SHA-256 are shown. All selected examples remain `not_reviewed`.

Three displayed tables contain provenance, query/signature/code-point details,
and counter reconciliation (counts in lookups; 18 queries per arm). There are
no figures, model calls, downloads, datasets, or production measurements.
Exact hits bypass encoding; other queries have identical cosine 1, so numeric
guard behavior is isolated. ASCII `-`, Unicode `−`, and no sign are distinct.
Attached digits and comma decimals are included, as are deliberate unsafe
same-signature hits for spaced signs, en dash, and changed operations.

This is lexical protection, not mathematical equivalence: other dashes are not
minus operators in this extractor; binary subtraction is not parsed/evaluated.
Answers are opaque preservation-test payloads, not mathematical gold. Guard-off
sign-change hits illustrate possible wrong reuse, not measured accuracy.
Threshold 0.95 is not tuned. Only the offline illustration for week05:55–56 is
covered; the 100-pair real evaluation and deployment theta remain pending.
See also [AP457's lexical contract](cache_unicode_minus_README.md).
