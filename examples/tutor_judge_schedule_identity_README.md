# Tutor fixture schedule identity — AP503

This closes only the offline fixture schedule identity validation subcriterion
for **week05:51**. It is not evidence of agreement with a real LLM judge, an
independent human review, or completion of the 20-question Tutor evaluation.

`FixtureJudgeClient(responses)` requires a `Mapping`, not a list of pairs,
generator, string, or other iterable accepted by `dict(...)`. Each key is a tuple
`(config, id, mode, payload_hash)`:

- `config` and `id` are nonblank strings, preserved verbatim (including leading
  zeros and any surrounding whitespace); no coercion or trimming is performed.
- `mode` is exactly `full` or `hint`.
- `payload_hash` is exactly 64 lowercase hexadecimal characters, matching the
  current packet's SHA-256 hexdigest format. Format validation does not establish
  membership in a particular packet. Use `replay_identity(item)` to bind entries
  to the packet's actual payload hashes.

Malformed keys raise `ValueError` at construction, before generate/replay;
non-mapping schedules raise `TypeError`. Values still must be `FixtureResponse`
or `Exception`. Construction does not inspect mapping truthiness and deep-copies
the schedule, isolating it from later source-container and nested-value changes.

A well-formed schedule may be incomplete. A missing exact identity remains that
item's `client_exception`, with `scores=None`, not a zero score or constructor
failure. Replay does not retry or fall back to live inference. Provenance stays
`reviewer_kind=fixture`, `review_status=not_reviewed`; usage/cost stay `None`
(unknown). Packet schema, rubric parser, prompts, and real agreement gates are
unchanged. All examples and tests use synthetic fixtures only.

Run from the repository root (offline):

```sh
.venv/bin/python -m pytest tests/test_tutor_judge_schedule_identity.py tests/test_tutor_judge_replay.py -q
```
