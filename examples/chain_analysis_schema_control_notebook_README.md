# AP491 — Offline three-gate control

Open `notebooks/chain_analysis_schema_control_offline.ipynb` and Run All with the
repository `.venv` kernel. No API key or dataset is required. Production
`src.chains.chain.run_chain` is imported; prompts/schema are not modified.
The companion view module only authors fixtures, injects tapes, reconciles traces,
filters pandas tables and plots stopping counts. Network and default factory
are forbidden during every replay.

Eight explicit tapes × C2/C2-mix = 16 runs, 40 calls. Three invalid Analyze
controls stop before Solve. Valid LaTeX survives JSON and Solve prompt rendering.
The valid-schema correct/wrong plan pair demonstrates that structural validity
does not certify plan semantics. Both deliberately receive the same scripted
solution: this is not a test that a real solver follows a plan. The same-solution
Verify true/false/broken-JSON triple separates acceptance from correctness.
False with one retry leads to Solve/Verify again with feedback; broken JSON
stops unknown without consuming the remaining retry budget. C2 retains the
attempted solution for diagnostics even when Verify does not accept.

`CASE_ID`, `CONFIG`, `STEP`, `STOP` are editable filters (`None` = all).
Trace tables expose text, parsed JSON, errors, attempt, tier and rendered prompt.
One count plot has zero baseline, labeled axes, legend and explicit denominator.
Seed 491 is provenance only (no random sampling). Fixture SHA-256 is printed;
all cases are authored controls, `review_status=not_reviewed`. All real-model
quality, costs, usage and latency are unknown, not zero. No human review claim.

This is distinct from notebook 95 / AP095 Analyze on/off ablation and AP470
repeated Verify acceptance risk: here the question is separation of structural,
semantic-design and acceptance gates, not comparative model performance.

Artifacts: `data/processed/autopilot/20261222-sol2/artifacts/AP491/` contains
fixture, full synthetic call/trace replay, gate table and stopping-gate figure.
Notebook tests launch a fresh kernel, compare saved outputs and check trace parity.

```bash
.venv/bin/python -m pytest tests/test_chain_analysis_schema_control_notebook.py tests/test_chain_analyze_contract.py
git diff --check
```
