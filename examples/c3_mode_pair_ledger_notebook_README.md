# C3 paired mode ledger notebook (AP691)

Open `notebooks/c3_mode_pair_ledger_offline.ipynb` and Run All with the repo
`.venv` Python kernel, from repo root or `notebooks/`. No credentials, downloads,
labels or heldout files are required. The notebook calls AP170's current
`examples.c3_mode_pair_offline.run_example()` inside a network/default-client guard.
It does not modify the harness or production chain.

Four fixed **synthetic** question pairs produce eight runs: first-pass Verify,
one repair, retry exhaustion, and unknown telemetry. No random draw is made
(seed not applicable). Review defaults to `not_reviewed`.

Tables show both pre-Tutor trace SHA256 values, 24 question/mode/stage ledger
totals, 12 full-minus-hint stage contrasts, and eight sanitized outcomes.
Units are calls, tokens, USD and seconds **per run/stage**, not measured API
billing or machine latency. Unknown telemetry remains `unknown`, with per-field
unknown-call counts in the stage table. Missing Tutor after Verify failure is a
structural zero; its diagnostic text is never displayed as an answer.

This is an offline parity/accounting UI, **not pedagogical evaluation**, answer
drift analysis, a rubric/packet, accuracy measurement, or val/test evidence.
No population-level p50/p95 claim is made from these four constructed cases.

Verification:

```bash
.venv/bin/python -m pytest tests/test_c3_mode_pair_ledger_notebook.py tests/test_c3_mode_pair_offline.py -q
git diff --check
```

Tests clear outputs and execute a fresh kernel with an independently installed
network block, parse actual displayed HTML cells, reconcile against independent
ledger sums, and reject value/mode/unknown/hash/output mutations. Saved outputs
are checked too. AP691 evidence is under
`data/processed/autopilot/20261222-sol2/artifacts/AP691/`.
