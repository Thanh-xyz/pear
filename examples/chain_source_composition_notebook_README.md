# AP257 — Source-composition notebook (AP237 interface)

Open [`83_chain_source_composition_offline.ipynb`](../notebooks/83_chain_source_composition_offline.ipynb)
and Run All from a fresh repo `.venv` kernel (working directory: repository root or `notebooks/`).
It imports [`fixed_fixture` / `analyze`](chain_source_composition_offline.py), whose comparator
is [`eval.chain_comparison`](../eval/chain_comparison.py). No API, credentials, dataset download,
gold/split edits, chain configuration edits, or audit-rule reimplementation is needed.

## Offline checklist completed

- Separate source coverage, locked-weight, overall/common-scope, source delta, weighted-result,
  telemetry, and Verify-availability tables. Manifest, observed, matched and graded-pair counts
  are distinguished. Cost/latency stay null; Verify rounds are explicitly unknown.
- Zero-anchored signed plot: C2 minus C0 in percentage points, source graded-pair denominators,
  legend and hypothetical target weights. Naive marginals appear **only in a warning section**.
- Read-only cached source filter, empty-selection example, ≤10 review previews and
  `review_status=not_reviewed`. Selection does not alter the overall pairing or weights.
- Deterministic fixture and locked-weight SHA-256, helper/comparator file hashes, saved tables
  and PNG from clean-kernel execution. No random seed is needed for the fixed fixture.
- Regression coverage for original inputs, whole missing source, missing C0/C2 for a source,
  missing correctness and no observations. Missing positive-weight strata leave the weighted
  delta null; they are never renormalized. Transport errors remain separate from unknown
  correctness and wrong answers; routing metadata is not a correctness grade.

## Expected synthetic interpretation

22 manifest identities; each configuration observes 14; 6 matched pairs comprise 4 graded,
1 transport-error and 1 unknown pair. Both sources have 11 manifest identities and 2 graded
pairs. Easy/hard paired deltas are +100/−50 pp. The paired observed-scope delta is +25 pp;
the hypothetical locked target (easy .75 / hard .25) yields +62.5 pp. These are different
estimands, **not evidence of real chain superiority**. The intentionally naive marginal
subtraction is invalid for that comparison and is not promoted to an official metric.

Weights are declared by the fixed fixture before inspecting outcomes, not estimated from
source frequencies or fitted to correctness. Hashes identify this assumption and inputs.
The synthetic source called `hard` is **not the project's real hard question set**.

## Limits / coordinator checklist

This closes only the offline analysis interface supporting week05 lines 44/62 and week07
results discussion. **The real hard-set benchmark is not run or complete**: real C0–C3
accuracy/cost/latency/Verify measurements, hard-set plots, justified target weights and
confidence intervals remain pending. No CI is computed here and there is no chain-better
claim. Do not tick the full week05 hard-set requirements based on this fixture.

Checks:

```bash
.venv/bin/python -m pytest tests/test_chain_source_composition_notebook.py tests/test_chain_source_composition_offline.py -q
git diff --check
```

Execution evidence and exported table/PNG artifacts live under
`data/processed/autopilot/20261222-sol2/artifacts/AP257/`; the notebook itself retains outputs.
