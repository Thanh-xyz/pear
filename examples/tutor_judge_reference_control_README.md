# AP537 — Tutor reference-presence control (offline)

Run from the repository root:

```bash
.venv/bin/python -m examples.tutor_judge_reference_control_offline
.venv/bin/python -m pytest tests/test_tutor_judge_reference_control_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/tutor_judge_reference_control_offline.ipynb --inplace --ExecutePreprocessor.timeout=180
```

The notebook is the main interface; both interfaces use the same harness. Two
synthetic items (full/hint) yield four condition-specific prompts, built by the
real `build_llm_judge_prompt`. No production evaluator/schema changes are made.
Nonblank references are required; missing references fail rather than creating
two identical conditions. All source packet hashes are validated before pairing.

For each sealed item, question, response, mode and four-criterion rubric remain
unchanged. Only the original reference block is inserted/withheld. The ledger
records source/pair/condition identities, prompt and common-field SHA-256 digests,
plus the exact block, insertion offset and prefix/suffix hashes. Reconstructing
the shown prompt from the hidden prompt proves the scope of the change. Digests
detect changes; they are not authentication. A hidden condition retains the
solution unchanged, including an answer already contained in the solution; it
does not promise that the answer is absent from all text or hashes.

Parser-only responses are fixed fixtures, **reviewer_kind=fixture** and
**review_status=not_reviewed**, never real human/judge agreement input. Their
constant scores are not observations or agreement estimates. The existing
packet agreement gate rejects them on either real-reviewer side.

This verifies counterfactual **prompt design only**. It does not measure gold
anchoring, actual scoring bias, judge quality or human–judge agreement. No model
API, catalog, credentials, training, dataset gold changes/swaps or split changes
are involved. Usage/cost and real effect estimates remain null/unknown. The real
20-question scoring and independent agreement milestone remains open. Any future
live experiment needs separate authorization and a balanced, predeclared design.
