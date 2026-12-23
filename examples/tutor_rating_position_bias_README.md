# AP296 — Tutor position crossover (offline fixtures only)

Run from the repository root:

```sh
.venv/bin/python -m examples.tutor_rating_position_bias_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP296/run
.venv/bin/python -m pytest tests/test_tutor_rating_position_bias_offline.py
```

This harness reuses the AP242 blind sheet, seeded opaque `review_id` mapping,
packet hashes, hint/full modes and unchanged four-axis rubric. It does not revise
shared evaluators or calculate human/judge correlation. Eight identities comprise
two synthetic questions × two configurations × two modes, not twenty real questions.

## Locked crossover and fixtures

The same eight payloads occur once in schedule A and once in its exact reverse B.
Both schedules keep identical review IDs, content and private identity/hash mapping.
The public `reviewer/schedule_A.json` and `schedule_B.json` are blank, `not_reviewed`
and configuration-blinded. Keep `private/result.json` (packet, mapping, positions,
policy, fixture analysis and hashes) away from reviewers. Synthetic question and
response text contain no configuration names; paired configurations use identical
neutral text for each question/mode. Tests check both text fields on both public
schedules against the private bindings and reject configuration-name leakage.
For real content, blinding still cannot guarantee that a reviewer cannot infer a
configuration from writing style.

The policy is fixed in code before ratings: content score is 2 for question 001
and 3 for 002 on all four axes. The content-invariant arm leaves this unchanged;
the early-bonus arm adds exactly 1 at positions 1–4 of either schedule. Thus every
score is in 1–5, and every late-minus-early difference is respectively 0 or −1.
Imported ratings assert only `fixture`, never human or live judge. The packet and
public sheets remain `not_reviewed`; only separate simulated returns are `reviewed`.

## Pairing and denominators

Returns are validated and imported by opaque review ID, then paired by original
`(config, id, mode, payload_hash)`. Returned row ordering is irrelevant. Scheduled
position is recovered from the pinned export, never from the returned row index.
The trusted packet/mapping must be retained; hashes detect corruption, not authorship.
Mapping, payload, schedule and policy changes are rejected against reconstructed
exports and the reference mapping, including a regenerated mapping with another seed.

Per-cell output contains both signed B−A and signed late−early. Summaries report
overall, each position in A, configuration, mode, criterion, config×mode×criterion,
and position×config×mode×criterion, with expected/observed paired-cell denominators
and distinct-identity counts. Overall there are 32 paired criterion cells from eight
identities. Axes/repeated presentations are **not independent observations**; no
confidence intervals or significance claims are made. B−A averages to zero even
in the biased arm because early/late changes cancel; oriented late−early is −1.

Configuration blinding alone does not remove position/fatigue bias. Reversing
order isolates the prespecified simulated positional effect while holding content
fixed. It does **not** identify fatigue separately from period, recall, carryover,
reviewer differences or order interactions in real sessions. A real study would
need prespecified allocation, reviewer/period controls and handling of carryover.
This simulation does not prove that any real judge is biased and does not score
Tutor quality, close the twenty-question checklist, or replace human-vs-judge review.

## Reproducibility and boundaries

Seed 296, canonical JSON hashes, pinned payload/mapping hashes, schedule hashes,
policy hash and full result hash are deterministic. Exports use exclusive creation
(no overwrite; multi-file export is not transactional). Network socket creation,
name resolution and connections fail closed during `run_example`; tests exercise
the guard. No model client, credentials, inference or labeling are used. Usage/cost
are unknown (`null`), not inferred from fixtures. Tests cover hand arithmetic,
shuffled returns, corruption, role/score validation and deterministic exports.
