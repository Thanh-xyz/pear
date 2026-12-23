# AP528: offline six-shot composition control

Run from the repository root:

```sh
.venv/bin/python examples/llm_fewshot_composition_offline.py --output data/processed/autopilot/20261222-sol2/artifacts/AP528/replay.json
.venv/bin/python -m pytest tests/test_llm_fewshot_composition_offline.py tests/test_llm_fewshot_composition_notebook.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/llm_fewshot_composition_offline.ipynb
```

This is a **plumbing test with preregistered fixture responses**, not evidence of
a causal composition effect on any real LLM. No model/API, credentials, production
prompt edits, downloaded data, real validation evaluation, or gold changes occur.
The production `LLMRouter` and prompt builder are imported unchanged; the notebook
imports this harness, rather than duplicating routing/audit logic.

Both schedules contain exactly six synthetic train examples. Balanced ratings
are `[1,2,3,3,4,5]` (easy/medium/hard = 2/2/2); easy-heavy ratings are
`[1,2,3,1,4,2]` (4/1/1). Only one-based positions **4 and 6** are replaced by
different synthetic records. Positions 1,2,3,5, the six-question evaluation panel,
threshold 0.5, router tier flash and production prompt template are fixed.
Changing composition necessarily changes example content/identity: this is not a
label-only intervention and does not isolate composition from semantic content.
The fixture schedule is frozen before execution, keyed by composition and query
ID, not chosen using outputs. Seed 528 is an identifier: no random draw occurs.

The result contains per-position IDs, full synthetic-only provenance records,
record/text hashes, fixture/schedule/panel hashes and exact rendered prompt ledger.
ID, exact content and group collisions are rejected before dispatch, both within
and across train/panel. All fixture records default to `not_reviewed`.
The shared `validate_examples` audit reports PASS on balanced and an **expected
difficulty_distribution FAIL** on easy-heavy: that arm deliberately violates the
production composition policy and is not eligible for production adoption.
Snapshot hashing identifies in-memory synthetic records, not a real dataset
snapshot or independently verified provenance.

Six ID-matched pairs separately report difficulty, routed tier and fallback.
Difficulty change uses only both-valid responses (2/3); tier change uses all six
pairs (1/6), fallback change all six (2/6). The within query changes 1→2 while
remaining tier 0. Parse/client errors remain distinct, difficulty stays null on
failure, and a valid difficulty 5 is not conflated with fallback merely because
both route to tier 2. All overhead/cost/usage remains null/unknown.
Reversing the panel changes display order only; comparisons are joined by ID.

This closes only the offline countercheck for week04 line 31. It does **not**
complete the real-train provenance, real validation experiment or measured
overhead requirement (line 34); those remain pending under an authorized live
experiment. Existing order/count ablations are neither rerun nor reinterpreted.
