# AP343 — missing votes, offline only

Run from repository root:

```sh
.venv/bin/python -m examples.self_consistency_vote_missingness_offline
.venv/bin/python -m pytest tests/test_self_consistency_vote_missingness_offline.py tests/test_self_consistency_diagnostics.py
```

The example dispatches the **real** `run_self_consistency_cascade` to a fake
generator and reconciles every invoked tier with `majority_consensus` and the
existing trace diagnostics. All fixtures and gold strings are synthetic and
fixed before inference; no configuration, keys, datasets or labels are loaded.
`fixed_fixture()` returns a fresh construction and its hash is recorded.

## Hand-calculated witnesses

Both selective schedules begin with latent votes `[42,42,9]` (2 correct / 3).
Dropping the wrong vote leaves `[42,42,null]`: extraction coverage 2/3,
agreement 2/2, observed vote accuracy 2/2, selection bias +1/3, local acceptance.
Dropping a correct vote leaves `[null,42,9]`: same coverage 2/3 and one missing
vote, agreement 1/2, observed accuracy 1/2, bias -1/6, escalation to Flash.
The observed-accuracy gap is 1/2 despite identical latent answers. Both final
answers are correct because the fixed Flash control returns 42 three times;
this is not evidence of real-world rescue performance.

`[42,"",null]` has agreement 1/1 = 100% but only **one matching vote**, so
cannot meet the unchanged absolute `min_votes=2`. It escalates and makes six
calls, with synthetic cumulative latency 3×1 + 3×2 = 9 seconds. An all-missing
control reaches Pro fallback with nine calls and 21 synthetic seconds; its
absent final answer has **null correctness**, not incorrectness.

## Denominators and parser caveat

The pandas table has one row per **invoked** tier: requested_calls=3 is that
tier's batch, not a promise to invoke all tiers. observed_calls counts returned
payloads, even empty/invalid ones; missing votes are not unmade API calls.
Extraction coverage uses requested calls; agreement uses extractable votes;
matching_requested_fraction uses requested calls. Correctness uses independent
fixed gold and extractable votes, never consensus as its gold. Unknown gold,
missing answers and undefined ratios remain null. Terminal Pro fallback is not
consensus acceptance and does not escalate beyond Pro.

Production `_answer` accepts nonempty raw text when structured extraction fails.
Thus `no numeric result available` is still a vote, not a missing vote. The
prose control makes that limitation explicit. Null and non-string `{}` are
unextractable payloads; empty strings are empty votes. No stricter parser is
silently inserted into the cascade. Transport exceptions/retries are not modeled.

Latency is the sum of fixed synthetic serial-call metadata, not wall-clock
measurements. Cost and token usage are unknown, not zero. Results address only
the **offline robustness sub-check** for week04 lines 39 and 44. They do not
close the overall checklist, change cascade policy/thresholds/routing labels,
or replace or alter any validation-run result. Coordinator owns checklist updates.
