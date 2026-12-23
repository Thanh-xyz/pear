# AP302 — notebook prior-only cache sensitivity

Interface: [cache_prevalence_shift_offline.ipynb](../notebooks/cache_prevalence_shift_offline.ipynb).
Logic is imported unchanged from [AP297 harness](cache_prevalence_shift_offline.py);
see its [metric contract](cache_prevalence_shift_README.md).

Run from repository root, no key/model/download needed:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/cache_prevalence_shift_offline.ipynb
.venv/bin/python -m pytest tests/test_cache_prevalence_shift_notebook.py tests/test_cache_prevalence_shift_offline.py
```

The tests execute a fresh kernel with socket connect/connect_ex, connection helper
and DNS blocked inside the kernel, compare saved and fresh JSON output against
the harness, and check table denominators and figure labels. No external fixture
file is generated. Hashes of the deterministic synthetic fixture, ordered corpus
and lookups are printed in saved output; seed is null because no sampling occurs.
Human/independent review status remains `not_reviewed`.

## Acceptance mapping

- [week05.md:56](../docs/templates/weeks/week05.md#L56): interpretation of hit
  rates and precision, not a new theta sweep or real paraphrase collection.
  Each observed conditional numerator is 1 and denominator is 2; c=w=f=0.5.
  At p=0.25 precision is 0.2; at p=0.75 it is 3/7 despite unchanged rates.
- [week05.md:58](../docs/templates/weeks/week05.md#L58): **not measured/closed**;
  hit/miss latency and deployment cost remain unknown.
- week08 Run All: saved output from clean kernel; one two-panel figure, explicit
  probability units, legends and zero-based y axes.
- Unlike AP258 (`84_cache_repetition_tradeoff_offline.ipynb`), prevalence here is
  the mixture weight of pair classes, not frequency of repeated requests. Unlike
  AP250, this is not grouped bootstrap or an uncertainty interval.

Projection counts are **expected per 100 hypothetical requests**, not observations.
Coverage denominator is hypothetical requests; precision denominator includes
correct-entry, wrong-entry paraphrase and adversarial false hits. The balanced
fixture's 1/3 precision is not deployment precision. Integer replicas reuse frozen
outcomes and do not add independent evidence. All-zero analytical rates produce
zero coverage and null precision; missing rates are rejected, not imputed as zero.

Only prior weights change. Within-type distributions, corpus/order, embeddings,
number guard and theta stay fixed. Real distribution shifts can invalidate the
conditional probabilities. Correct target entry is not proof of answer validity.
No production writes, API calls, threshold selection, gold/split changes or CI.
