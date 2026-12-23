# AP234 — synthetic paraphrase stability (offline)

Run from the repository root:

```sh
.venv/bin/python -m examples.llm_paraphrase_stability_offline
.venv/bin/python -m pytest tests/test_llm_paraphrase_stability_offline.py
```

Optional `--output-dir PATH` exports observations, pairs, overhead, summary and
metadata as JSON, preserving unknown values as `null`.

## What is controlled

Four authored synthetic mathematical groups have two distinct, equivalent question
wordings each. Membership (`group_id`, `variant_id`) is locked before routing, not
derived from difficulty or chosen tier. Only wording in the actual question changes;
the real `LLMRouter` uses the same six few-shot examples, fixed threshold 0.5 and
group-keyed synthetic telemetry schedule in both conditions. A finite exact-prompt
fake factory prescribes eight responses. No solver, model API, key/config loading,
checkpoint, dataset download or deployment threshold change is involved.

Unlike AP233, the question and therefore prompt hash differ between conditions.
Unlike a real robustness experiment, the fake responses are deliberately chosen
interventions: the harness does not discover model sensitivity or generate labels.

## Expected tool-level result

| Group | Difficulty | Tier (zero-based) | Interpretation |
|---|---|---|---|
| same-tier | 1 → 2 | 0 → 0 | Difficulty changes, tier does not |
| boundary | 2 → 3 | 0 → 1 | Crosses tier boundary |
| stable | 3 → 3 | 1 → 1 | Both stable |
| error | 1 → null | 0 → 2 fallback | Invalid JSON, not difficulty 5 |

Eight observations; four ID-joined pairs; three valid pairs, two difficulty
changes, one tier change, one fallback row and one excluded pair. Error pairs have
`null` change indicators and do not enter valid-pair change counts. Fallback tier
2 is the existing safety behavior, not evidence of a difficulty rating or label.
`status`, `parse_error` and client `error` remain separate in observations.

Input SHA-256 is canonical over sorted complete fixture rows (including prescribed
responses); group-identity SHA-256 covers only group ID, variant ID and wording.
Metadata has a separate schedule hash. Reversing fixture order preserves all
outputs after ID joins; changing telemetry cannot redefine group identity or
decisions. These hashes identify inputs, not certify semantic equivalence.

Overhead tables label known/unknown counts, known subtotals and strict totals.
Token and latency values are synthetic fixtures, not measured tokenization or
wall-clock latency; costs and real overhead remain unknown. No calibration,
accuracy or real paraphrase robustness is estimated. Tests deny network/default
clients and protected key/checkpoint reads, check finite dispatch, membership,
input immutability and metadata/order invariance. This closes only offline tool
evidence for week04 routing diagnostics, **not** the real validation run, nor
paraphrase robustness of any actual router model.
