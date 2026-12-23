# AP567 — notebook difficulty/tier, offline only

Notebook: [llm_difficulty_route_disagreement_offline.ipynb](../notebooks/llm_difficulty_route_disagreement_offline.ipynb).
Imports `run_example` and `compare_difficulties` from the existing
[AP525 harness](llm_difficulty_route_disagreement_offline.py); no new mapping,
audit rules, thresholds, prompts, few-shot labels or production changes.

From repo root:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/llm_difficulty_route_disagreement_offline.ipynb
.venv/bin/python -m pytest tests/test_llm_difficulty_route_disagreement_offline.py tests/test_llm_difficulty_route_disagreement_notebook.py
git diff --check
```

Run All starts a fresh kernel; opening from the notebook directory also works.
The eight pandas table outputs are metadata, summary, full ID-aligned pairs,
two fixed witnesses, and difficulty/tier count matrices for each condition.
One figure has four heatmaps, shared count limits 0–3, cell annotations,
reference/candidate axes and count colorbars. Every matrix sums to six IDs;
the displayed matrices are not row-normalized.

Both conditions have exact difficulty agreement **4/6** and ordinal MAE
**2/6 difficulty units**; mapped tier changes are **0/6 vs 2/6**.
Witness `s01` within-tier is 1→2 (local→local), whereas `s02` across-boundary
is 2→3 (local→flash): both absolute differences equal one, only one crosses
a tier boundary. This is agreement between authored SYNTHETIC lists,
**not routing accuracy against true labels**, correctness or real performance.

All fixtures and fixed witnesses are `not_reviewed`. The notebook displays
the SHA-256 of canonical fixture JSON (sorted keys, compact separators),
the harness file and production mapping source. Fixtures are deterministic,
with no randomness or RNG seed; there is no model observation or val/test read.
Live overhead, cost, latency and token usage remain `unknown`/`null`.

Tests rerun the notebook with socket/network and default client/router
construction forbidden, block heavyweight model/data package imports and
subprocess execution, spy on shared harness calls, compare actual tables
and matrix image arrays against the harness, and check saved outputs.

**Week04:33:** closes only the offline notebook illustration of the mapping
1–2→local, 3→Flash, 4–5→Pro. **Week04:34 remains OPEN:** real val inference
and actual overhead measurement have not been performed. Coordinator alone
updates shared tracking; do not tick the real experiment based on this UI.
