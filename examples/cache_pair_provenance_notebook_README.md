# AP158 — cache packet review interface

Open `notebooks/71_cache_pair_provenance_offline.ipynb` from the repository root
or its notebook directory. Run All with the repo environment:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/71_cache_pair_provenance_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_cache_pair_provenance_notebook.py tests/test_cache_pair_review.py tests/test_cache_review_pipeline_example.py -q
```

The four hand-authored synthetic pairs use two proposed labels (two each).
Every original case remains `not_reviewed`. Edit `STATUS_FILTER` and
`LABEL_FILTER`, or call `filter_pairs(..., pair_id='010')`; returned nested
records are independent deep copies. Unknown filters yield no rows.
The filter is a view, not an approval action or an export bypass.

The separate `simulated_not_human` branch exercises `validate_pair_reviews`
and `to_cache_eval_pairs`. It does not certify a human review. Seven negative
probes produce seven findings, not seven bad rows: unreviewed export, modified
text, modified content hash, stale embedding hash, missing/extra embedding IDs,
and swapped embedding records. Embedding insertion order is reversed to show
ID/hash binding. Tests also rebuild reordered packet hashes through the public
builder and verify per-ID vectors, text and labels; packet hashes themselves
are order-sensitive under the current contract.

Each execution creates a fresh timestamped artifact directory via
`src.reporting.new_report_run`. The notebook writes only its artifact directory,
including strict JSON packet sidecars and summary, coverage/findings CSVs,
coverage PNG, `report.md`, and a SHA-256 manifest. Tests override the directory
to a temporary location. No real packet, gold, module or shared template is
modified. The simulated sidecar is explicitly named and never exported as real
evaluator labels. Adapter results stay in memory; no threshold is chosen and
no evaluator sweep, encoder, Flash or other live model is invoked.

The chart denominator is two pairs per branch/proposed label (four per branch).
Original and simulated branches contain the same pairs, not eight independent
observations. Human review coverage is 0/4. Hash validation establishes integrity
against a separately retained trusted reference, not reviewer authenticity or
the quality/origin of synthetic vectors. Generating and reviewing the actual
100-pair Flash set remains a separately authorized class B task.
