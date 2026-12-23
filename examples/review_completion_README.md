# Review completion (offline, evidence-only)

`eval.review_completion.summarize_review_completion(reference, edited)` calls
`validate_reviews` **before** aggregation. Keep the reference independently trusted;
a SHA-256 digest is an integrity check, not authentication. Do not replace the
reference with the edited copy. Packets and datasets are never modified.

Synthetic example (no actual human review, no model API):

```python
import copy
from eval.error_review import build_review_packet, load_review_packet
from eval.review_completion import summarize_review_completion

reference = build_review_packet([
    {"id": "0001", "question": r"Synthetic: $x^2 + \alpha$",
     "source": "synthetic", "predicted_tier": 0, "label": 2},
    {"id": "0002", "question": "Synthetic only", "source": None,
     "predicted_tier": 2, "label": 0},
])
edited = copy.deepcopy(reference)
edited["cases"][0].update(review_status="reviewed",
    reviewer="synthetic-fixture", comment="Simulated entry, not a math decision")
report = summarize_review_completion(reference, edited)
print(report["by_route"].to_string(index=False))
print(report["by_source"].to_string(index=False))
print(report["by_reviewer"].to_string(index=False))
print(report["pending"].to_json(orient="records", force_ascii=False))
# For real packets, load BOTH using load_review_packet(path); never pandas
# inference on CSV identities. Publish outputs to a NEW artifact, not a dataset.
```

Here `n_input=2`, selected=2, reviewed=1, pending=1. Under-route has
available=1, requested=30, selected=1, shortfall=29, reviewed=1,
not_reviewed=0, coverage=1.0, completion_requested=1/30. Over-route has
available=1, requested=20, selected=1, shortfall=19, reviewed=0,
not_reviewed=1, coverage=0.0, completion_requested=0.0.

## Interpretation / export contract

- `n_input` is the whole original input (may include exact/excluded routes),
  **not** a per-route or review count. `by_route` always contains both routes.
- Coverage = reviewed / selected; requested completion = reviewed / requested.
  Zero denominators are `None`, not a fabricated perfect score. Shortfall is
  missing sampling supply, distinct from selected-but-not-reviewed cases.
- `by_source`, `by_reviewer`, `by_source_reviewer` group **selected** cases by
  route. They cannot reconstruct unselected source populations or reviewer
  quotas. Missing/blank identifiers are `<unknown>`; literal `NA` is preserved.
  Structured source values are canonical JSON text. `<unknown>` is a reserved
  display bucket; an actual identifier with that name shares the bucket.
- `pending` has string `id`, `source_hash`, route, source, reviewer and explicit
  status. Export as JSON records to preserve leading zeros. Comments/source
  question payloads are deliberately not copied into completion outputs.
- A comment (even saying “reviewed”) never changes `not_reviewed`. A nonempty
  reviewer name does **not** establish human identity. Explicit `reviewed`
  counts are workflow declarations, not verified mathematical conclusions.
- No comment taxonomy, gold update, dataset correction or week07 checkbox is
  inferred. The 30/20 actual manual reviews still require independent evidence.
- Only the caller's trusted metadata supplies available/requested/input totals;
  integrity cannot prove the original sampling population was truthful.
