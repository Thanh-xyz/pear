# AP620 — independent AP375 output regression

Run offline from the repository root:

```sh
.venv/bin/python -m pytest tests/test_self_verify_prevalence_output_regression.py -q
```

The new suite starts a clean Jupyter kernel, clears pre-existing outputs, blocks
socket connections/DNS, and executes the unmodified AP375 notebook. It parses
actual HTML counts, rates, denominator and missing-verdict tables, not the JSON
audit payload or helper-generated expectations. A `plt.show` wrapper captures
line coordinates, legends, labels and limits at display time. The source notebook
is asserted byte-identical after execution. Set `AP620_ARTIFACT_DIR` to save the
executed copy and HTML/artist/probe evidence; the source is never rewritten.

The independent oracle enumerates the locked fixture specification: every five
correct solutions produce four yes verdicts; every five incorrect solutions
produce one yes. It imports neither fixture nor scoring/transport helpers.
Populations have 100 incoming solutions and 0/20/50/80/100 incorrect solutions.
Accepted precision uses TP/(TP+FP), accepted risk FP/(TP+FP), while wrong returns
per incoming use FP/100. Missing conditional classes yield NaN, not zero.
Precision at 20/50/80% wrong is 16/17, 0.8, 0.5. The separate 20-case missing
probe keeps 10 yes, 9 no, 1 unparseable, with the unparseable case still correct.
Negative controls corrupt displayed precision and reverse plotted prevalence;
the same output validators must reject these mutations.

## Limits

This locks synthetic output correctness only. Fixed sensitivity/specificity
under prevalence transport is an assumption, not evidence that conditional
rates stay stable on real data. The helper takes **correct** prevalence while
the plotted x axis is **incorrect** prevalence (conversion is `1-p`). Missing
verdicts are excluded from the transport population, never coerced to no or
incorrect. Correctness after escalation, real-model validation, deployment
prevalence, usage and cost remain unknown. No live API, policy changes, notebook
changes or production helper changes are part of AP620. Only the offline
regression supporting week04:42 is eligible for closure; the full validation
criterion remains open.
