# AP629 — rendered cascade ablation regression (offline only)

Run from the repository root:

```sh
.venv/bin/python -m pytest tests/test_cascade_local_contribution_output_regression.py tests/test_cascade_local_contribution_notebook.py -q
git diff --check
```

The regression test reads **saved HTML output**, not just notebook variables,
and repeats the checks after execution in a fresh network/client-blocked kernel.
An independent, ID/tier/vote-addressed schedule in the test declares gold,
responses, visited tiers and synthetic per-call telemetry. It does not call the
harness or its accounting/view helpers to obtain expected results. HTML tables
are parsed with the standard library; comparisons join by explicit keys, reject
duplicates and tolerate row reordering. Numeric display precision is compared
with tolerance; missing complete totals remain unknown, never zero.

Contract: five paired IDs, ten arm rows and 45 calls. Three-tier uses 27 calls
(15 local, 9 Flash, 3 Pro); two-tier uses 18 (0 local, 15 Flash, 3 Pro).
Correctness against separately declared gold is 4/5 versus 5/5. Local avoids six
Flash calls in two cases, but one is an incorrect accepted local consensus;
it adds 15 local calls overall. Thus fewer cloud calls are not necessarily
fewer total calls, and consensus is not correctness. Complete synthetic cost
and cumulative latency totals are unknown in both arms because telemetry is
missing; known subtotals are not replacements for those totals.

The actual notebook Matplotlib axes are inspected in the kernel: bar heights
are associated with ID ticks, missing values have unknown annotations, and
labels/legends must exist. No oracle figure is redrawn. The cached local_wrong
selector is also executed with a single-arm display: paired HTML and its real
figure must still retain both arms and the +1 correctness delta.

Negative controls corrupt rendered HTML (delta sign, missing paired arm,
unknown-to-zero) and mutate an actual notebook bar; each must be rejected.
The notebook and helper are never rewritten. Executed notebooks and Jupyter
temporary artifacts belong to pytest's `tmp_path`/temporary runtime facilities.

This closes only the **offline regression** part of week07:27. It does not
measure real ablation, prevalence, billing, transport or wall-clock latency,
authorize live calls, or change production TIERS, routing policy or thresholds.
