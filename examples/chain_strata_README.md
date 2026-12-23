# Offline chain strata — synthetic example, NOT real benchmark results

`eval.chain_strata` creates descriptive rows for `(split, normalized mode, config)`.
It calls the existing public evaluator for global validation **before** filtering,
then summarizes each isolated stratum using that same evaluator. It does not
change the evaluator or runner, call models, calculate paired deltas/CI, or load
held-out data automatically. No pooled accuracy/cost is returned.

Run this synthetic example from the repository root (no dataset/API required):

```python
from eval.chain_strata import summarize_chain_strata

records = [
    dict(id="synthetic-same", split=split, config="C3", mode=mode,
         label=3, final_text="synthetic answer", correct=True)
    for split in ("val", "test")
    for mode in ("hint", "full")
]
report = summarize_chain_strata(records)
assert report["n_input"] == report["n_selected"] == report["n_strata"] == 4
assert all(row["n_total"] == 1 for row in report["rows"])
assert all(row["total_cost_usd"] is None for row in report["rows"])
```

For existing **synthetic** JSONL logs:

```bash
.venv/bin/python -m eval.chain_strata synthetic.jsonl
.venv/bin/python -m eval.chain_strata synthetic.jsonl --split val --config C0 --config C2-mix
```

The JSON `rows` list is a flat table suitable for `pandas.DataFrame(report["rows"])`.
All C0/C1/C2/C2-mix/C3 configs present in the selected logs are supported; missing
combinations are omitted, not fabricated as zero observations. Inputs determine
scope: to report a difficult-val subset, supply an explicitly curated subset;
the wrapper does not infer difficulty or claim all val questions are difficult.

Python selectors are checked before records are consumed or JSONL is loaded:
`split_name` is `None` or a non-blank string (arbitrary names are allowed and
matched verbatim). `configs` is `None` or a non-string `Sequence` of known config
names, such as a list or tuple; mappings, scalars, generators, non-string entries,
blank strings and unknown config names raise `ValueError`. `None` selects all
configs, while `[]` or `()` selects none. With valid selectors, all records are
still validated before filtering, even when the selection is empty.

## Denominators and unknowns

- Missing/null `mode` or `tutor_mode` share a null mode stratum; never infer full.
  Both aliases must agree when present, as required by the evaluator.
- Each row includes evaluator counts `n_total/n_valid/n_graded/n_error`.
  Accuracy uses only `n_graded`. Failures and ungraded successes are not wrong answers.
- Cost and latency coverage use **all stratum records**, including errors.
  `n_cost_known`, `n_latency_known`, `unknown_cost_count`, and
  `unknown_latency_count` expose coverage denominators. Known zero is measured.
- Strict `total_cost_usd`/`mean_cost_usd` remain null if any cost is unknown.
  `known_cost_usd` is only the measured partial sum (null if none known).
  Latency p50/p95 describe known measurements, not the unmeasured population.
- Explicit label 3 only: `label3_total`, `label3_valid`, `label3_error`,
  `label3_graded`, `label3_rescue_count`. Rescue rates use respectively
  `label3_total` and `label3_graded`; zero denominators produce null.
  `n_label_unknown` counts absent label metadata; it is never inferred from error.
- Without filters, sum of row `n_total` equals `n_input`. With filters it equals
  `n_selected`; validation still covers `n_input`. Invalid/duplicate unselected
  records therefore fail instead of disappearing.
- Results are deterministically ordered by split, mode, config; records within
  a stratum are sorted by verbatim ID before summary for permutation stability.

This describes synthetic plumbing only, not real evaluation quality, model
performance, pricing verification, or acceptance of Week 5 held-out criteria.
