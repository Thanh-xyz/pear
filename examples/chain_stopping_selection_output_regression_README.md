# AP621 — stopping-selection output regression

Run from repository root (no model API, no external data):

```sh
.venv/bin/python -m pytest tests/test_chain_stopping_selection_output_regression.py -q
```

The tests execute AP362 in a fresh Jupyter kernel, clearing saved outputs in memory,
blocking socket network/DNS operations and the default chain model factory. The
source notebook, helper and harness are not modified. Optional
`AP621_ARTIFACT_DIR` saves the executed copy and captured presentation JSON.

The independent specification duplicates six IDs, five known correctness pairs,
and the Analyze/Solve/Verify tape. Expected values are not obtained by calling
the view or harness. Tests parse actual emitted HTML tables, intercept dictionary
display calls (paired summary/accounting), and snapshot actual figure artists at
`display(fig)`, rather than merely checking view dictionaries.

Observed final-loop groups have sizes 6 / 2 / 4; reached Verify populations are
6 / 6 / 4 across (budget, round) = (0,1), (1,1), (1,2). The paired table keeps
all six IDs, including unknown correctness. Accuracy delta is 1/5, not 1/6.
Paired total latency delta is 12 **synthetic tape seconds**, not wall-clock
runtime. Step p50/p95 are fixed tape call quantiles (Solve 2 s, Verify 1 s), not
measured model performance. Accounting reconciles 44 calls and 16 Verify calls
with traces, ledgers and the final-loop histogram. Missing latency and empty
oracle controls retain all IDs; unknown usage/cost remains null, not zero.

Negative tests corrupt reached HTML, paired denominator/delta, and histogram
artists and require rejection. Passing tests provide only offline table/figure
evidence for week05:44/:62. They do not establish hard-set chain accuracy,
real cost/latency or an accuracy-cost frontier. The existing figure shows
selection, reached composition, step times and Verify histogram; cost is unknown.
Real-population validation and independent coordinator review remain pending.
