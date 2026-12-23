# AP435 — author-label crossover (offline only)

Open [the notebook](../notebooks/tutor_judge_author_label_bias_offline.ipynb).
Shared deterministic computation is in
[`tutor_judge_author_label_bias_view.py`](../notebooks/tutor_judge_author_label_bias_view.py),
which imports existing packet, blind-review and rubric validators. No audit rule,
real packet, gold, split or existing position-bias harness is modified.

## Ownership follow-up (AP6042)

AP435 originally created the shared helper outside its assigned write scope.
The AP6042 repair brief explicitly includes
`notebooks/tutor_judge_author_label_bias_view.py` alongside this README, the
notebook and its tests. This follow-up records the helper as an explicitly
assigned dependency; it does not rewrite AP435's historical scope or result.
No helper logic, notebook content, gold or split is changed by this repair.
Independent visual QA remains **pending**: successful execution, PNG presence
and figure-data assertions are not a visual inspection or human review.

Seed 435 fixes eight string solution IDs (four synthetic exercises × two modes).
Every ID retains its payload hash, rubric and presentation position in all four
condition/schedule combinations. Schedule B exchanges only author labels; hidden
labels are masked. The private assignment table is for demonstration/pairing, not
judge distribution. A locked synthetic rating schedule assigns +1 point when the
visible label matches a fictional judge family; hidden labels get no bonus.
The commitment hash includes policy, complete score schedule, design and packet
hash before analysis. Hashes detect changes, not authorship or authenticity.

Each condition has 8/8 complete pairs per rubric, 32/32 across four criteria.
Visible same-minus-other delta is +1; hidden negative-control delta is 0.
Balanced schedule B-minus-A averages cancel to 0 even in the biased fixture;
correlation or pooled schedule differences are not evidence of no bias.
Rubric cells are dependent, as are modes from the same exercise. No inferential
test, population estimate, real Gemini Pro call or human review is claimed.
All selected content remains `not_reviewed`; fixture scores are not human labels.
Usage, cost and real-model bias are unknown/null. This does not close the week05
20-question/live-judge/human-review checkbox.

From repository root (no network or model credentials required):

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/tutor_judge_author_label_bias_offline.ipynb
.venv/bin/python -m pytest -q tests/test_tutor_judge_author_label_bias_notebook.py
```

The tests execute every code cell with network and the default model client
blocked, check identity/position invariants, exact paired values, denominators,
determinism, commitment sensitivity, figure data and saved output presence.
