# AP704 — offline response failure matrix

Open [`chain_response_failure_matrix_offline.ipynb`](../notebooks/chain_response_failure_matrix_offline.ipynb).
Fixture wiring lives in [`chain_response_failure_matrix_view.py`](../notebooks/chain_response_failure_matrix_view.py);
all production validation, stopping and error normalization come from `src.chains.chain.run_chain`.
No production code, prompt, contract, gold or collection pin is changed.

## Reproduce from repository root

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/chain_response_failure_matrix_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_chain_response_failure_matrix_notebook.py tests/test_chain_response_error_boundary.py tests/test_chain_direct_response_contract.py -q
git diff --check
```

35 deterministic cases: 3 valid baselines (C0/C1/C3), 20 C3 failures
(four steps × sensitive string/object, blank/wrong-type content, transport),
4 malformed-JSON/schema cases (Analyze/Verify), and 8 C0/C1 response/content controls.
Seed 704 is an enumeration identifier, not evidence of statistical sampling.
Notebook prints fixture and engine SHA-256. Client ledger stores attempted steps/tiers,
not prompts, response payloads or exceptions. Network/default factory are blocked.
Tests compare the saved rendered matrix with a fresh execution, actual `run_chain`
return values and independent fake-client call ledger; unexpected downstream calls fail.

`solved_text` remains the Solve draft. Tutor failure retains it and Verify=True,
while final_text and applied Tutor mode are null. Verify failure keeps the draft
but final_text is the engine's safe refusal. Neither response failure nor absent verdict
is a math-error grade or routing label. All synthetic cases are `not_reviewed`.
Sensitive sentinels injected into error fields/exception bodies must not reach result
JSON or notebook output; this does not promise arbitrary model-text redaction.

This closes **only the offline error-response boundary contract** for Analyze/Solve/Verify/Tutor.
It does not replace 20 real questions, mathematical correctness checks, prompt quality,
Tutor rubric, paired hint/full evaluation or live transport verification.
C0/C1 transport-exception policy is unchanged and not exercised here.
No plots: the categorical matrix and trace/ledger tables expose all 35 cases directly.
