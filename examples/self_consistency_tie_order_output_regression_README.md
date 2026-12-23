# AP625 — display-level offline regression

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_self_consistency_tie_order_output_regression.py -q
```

The test executes AP438's notebook in a clean kernel, blocks network/DNS and
live-client imports inside that kernel, and leaves the source notebook unchanged.
It parses actual displayed HTML, including the summary, default selected witnesses
and traces, plus all 19 independently selected single-row witness/trace views.
At `plt.show`, it captures stacked answer rectangles and min/max calls rectangles.
Neither `result['table']` nor production consensus helpers supply expected values:
a frozen specification independently enumerates distinct permutations (3,4,6,6).

The k4/min_votes2 threshold tie is diagnostic, **not strict majority**: existing
first-seen selection yields answers 11 and 22 on 3/6 orders each. Below threshold,
6/6 orders escalate to Flash with 6 generation calls per order; local k3 uses 3.
Answers, escalation boundaries and calls are checked separately. Mutation controls
corrupt answer, tier, count, witness/trace row_id and both panels' bar heights.

All synthetic witnesses remain `not_reviewed`. Consensus does not establish
correctness. Usage, cost and latency remain unknown/null; call counts do not
measure latency. No real-data/API acceptance, routing-policy change, normalization
collision analysis or independent correctness review is claimed.

Set `AP625_ARTIFACT_DIR` to the brief's artifact directory to retain the instrumented
executed notebook and captured HTML/artists JSON. These are test artifacts, not
replacement source notebooks.
