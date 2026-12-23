# Shared Tutor replay notebook (AP164)

`notebooks/73_tutor_judge_replay_offline.ipynb` is a synthetic, fixed-response
inspection interface for AP155. It does not replace AP148, compute agreement,
call a model, or certify educational quality or human review.

From the repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/73_tutor_judge_replay_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_tutor_judge_replay_notebook.py
```

The notebook uses the existing `FixtureJudgeClient`, `replay_tutor_judge`,
packet builder and shared rubric. Eight C3 evidence rows (four string IDs × two
modes) cover valid rubric, malformed JSON, out-of-range score, client exception,
explicit response error, incomplete rubric, and absent schedule entry. These
are designed scenarios, not additional shared-adapter error categories.

Expected coverage: 2/8 complete (25%), 1/4 per mode; each criterion has 2 scored
and 6 missing rows. Shared outcomes: 3 invalid rubric, 2 client exceptions,
1 response error, 2 successes. Nullable integer scores preserve missingness.
Usage and cost stay unknown (`None`); all review statuses stay `not_reviewed`.

Tables expose packet/payload hashes, ID/config/mode, error category, criterion
coverage and denominators. `MODE_FILTER` and `ERRORS_ONLY` change only the final
metadata inspection table, never the coverage denominator or review status.
Seed 164 documents the deterministic fixture (no random sampling); the manifest
also records shared-module SHA-256 values and the packet hash.

Tests execute code cells with socket connections and DNS blocked, check identity
joins and schedule-order independence, reject modified content/hash and internally
valid replacement evidence against the trusted reference, and assert input
immutability. Saved outputs are checked separately after clean-kernel execution.
No charts are required: the small tables retain explicit units and denominators.
Do not infer model bias or pedagogy from these fixtures; real self/judge scoring
and bias analysis still require approved data, reviewers and live-call contracts.
