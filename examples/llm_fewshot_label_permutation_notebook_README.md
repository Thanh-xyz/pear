# AP563 — notebook view of AP540

From the repository root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/llm_fewshot_label_permutation_offline.ipynb
.venv/bin/python -m pytest tests/test_llm_fewshot_label_permutation_notebook.py tests/test_llm_fewshot_label_permutation_offline.py -q
git diff --check
```

The notebook imports `make_conditions`, `run_experiment` and `paired_table`
from [the AP540 harness](llm_fewshot_label_permutation_offline.py). It does
not define another router, parser, schedule or negative control. It supports
the offline week04:31–33 prompt-control/mapping subitems only, not validation
quality or production prompt selection.

Tables show all six example positions with before/after IDs, questions,
rationales, difficulty and one-based donor positions; the 18-row control
summary and identical difficulty histograms have six examples per arm.
Routing tables show all 15 observations and ten ID-paired comparisons,
including parse/client error flags and fallback status on both sides.
Difficulty change remains undefined for invalid-rating pairs. Five pairs
per comparison include three difficulty-comparable pairs. Synthetic tape
counts are not effect estimates.

**ScheduledClient is a synthetic response tape.** Responses are scheduled
independently for each condition/query. Routing changes cannot establish
causality or measure sensitivity on a real LLM. Fallback Pro is not an
observed difficulty. Real usage, latency and cost are null/unknown. There
are no API calls, model downloads or dataset reads. Source train examples
are unchanged; counterfactual labels are not gold. All probes remain
`not_reviewed`.

Seed 563 is an identifier, not an RNG seed: sampling is disabled. Output
metadata records source-example, router-file, fixture, schedule and harness
SHA-256 hashes. Only prompt hashes are displayed, not full prompts. Tables
are the complete visualization (no figures). Run All works from the root
or the notebook directory; saved outputs are required by the tests.

Tests execute a fresh kernel with network and the default model-client
factory blocked, verify exact shared-harness results and all displayed
before/after fields, validate missingness/denominators/hashes, and check the
warning immediately before fixture-result tables. Existing AP540 tests
retain responsibility for adversarial controls and production prompt
invariants. [AP540 details](llm_fewshot_label_permutation_README.md).
