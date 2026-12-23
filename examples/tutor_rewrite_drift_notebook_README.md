# AP264 — Tutor rewrite drift notebook

Open [`90_tutor_rewrite_drift_offline.ipynb`](../notebooks/90_tutor_rewrite_drift_offline.ipynb).
The notebook calls AP212 `run_example` / `results_table` without modifying the harness,
chain, prompts or gold. Its deterministic fixture hash is
`ac665968f55b613bff17a717a897b4851575ff7eb300c2fb0886bbb65e2875d2`.

It presents 24 synthetic runs: 3 cases × 2 configs × 4 arms, six upstream-equal
case/config pairs, a separate nullable correctness view, original Solve/final output,
and cost/call tables plus a two-panel figure. `filter_cached(frame, case_id=None,
config=None, arm=None)` returns a copy without rerunning the harness. Change the
arguments in the selected-example cell to explore the cached synthetic control.
All examples are `not_reviewed`.

Known synthetic costs are 0.03 USD before Tutor, 0.01 USD for Tutor and 0.04 USD
total per run; the unknown-usage case remains None. Cost chart denominators are
2 known / 3 runs in each config/arm group, while calls sum over all 3 runs.
Empty output is an invalid-text error, not a simulated transport failure. Hints
and errors are not false answers. Transport-error nullable scoring is tested at
the existing scorer boundary only; no transport-fault benchmark is claimed.

Run from repository root:

```sh
.venv/bin/python -m pytest tests/test_tutor_rewrite_drift_notebook.py tests/test_tutor_rewrite_drift_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/90_tutor_rewrite_drift_offline.ipynb --inplace
git diff --check
```

PNG inspection artifact: `data/processed/autopilot/20261222-sol2/artifacts/AP264/cost_calls.png`.
No network/model API, real judge, actual rubric scoring or 20-question real Tutor
acceptance is performed. Verify passed is not answer correctness. This is only
the offline diagnostic for week05 lines 28–29 and 49–50, not closure of those real
evaluation requirements or a replacement for AP170/AP225/AP242/AP251.
