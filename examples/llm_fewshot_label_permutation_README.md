# AP540 — offline few-shot difficulty-label permutation

Run from the repository root:

```bash
.venv/bin/python examples/llm_fewshot_label_permutation_offline.py --output data/processed/autopilot/20261222-sol2/artifacts/AP540/replay.json
.venv/bin/python -m pytest tests/test_llm_fewshot_label_permutation_offline.py -q
```

The baseline copies the current six `FEW_SHOT_EXAMPLES`. Identity uses the
identity permutation; the negative control assigns difficulty labels using
zero-based donor positions `(5, 4, 0, 1, 2, 3)`. All six assignments change,
while question, rationale, ID, order, count and exact difficulty histogram
`{1: 1, 2: 1, 3: 2, 4: 1, 5: 1}` stay fixed. Every other record field must
also remain unchanged. Source train records/provenance and global examples
are never modified; counterfactual labels are not corrected gold.

All arms use `build_difficulty_prompt` and the existing `LLMRouter` with an
injected strict fixture client, threshold 0.5 and router tier flash. There is
no live client, dataset loading or real val/test pass. Each ledger entry
contains the exact prompt, SHA-256 and independent fixed response. Restoring
only difficulty must yield byte-identical baseline prompts. Tests additionally
compare rendered example JSON and question blocks to isolate the intervention.

Five synthetic query IDs exercise stable output, difficulty change within a
tier (1→2), cross-tier change (3→4), malformed JSON recovery, and client failure.
Response schedules are explicit per condition and ID, not inferred from prompt
content. Identity uses exactly the baseline tape. Reordering the query panel
does not change ID-paired results. `paired`/`paired_table` separate difficulty,
tier and fallback changes; difficulty change is null unless both ratings are
valid. Error is not difficulty 3 or a model correctness label. All real usage,
latency and cost remain null/unknown.

**Synthetic only:** the response tape validates harness bookkeeping and
production prompt/router interoperability. It cannot establish whether an LLM
does or does not use few-shot labels, and the counts are not an effect estimate.
This supplies the label-only offline control for week04:31–33; live validation
still requires a separate authorized API contract. Artifacts are not reviewed
gold (`not_reviewed`). The JSON includes source/fixture/schedule hashes,
condition payloads, field changes, telemetry and ID-paired decisions.
