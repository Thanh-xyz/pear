# AP251 — offline blind-review notebook

Open `notebooks/79_tutor_blind_review_offline.ipynb` with the repository `.venv`
kernel; Run All from the repository root or `notebooks/`. No model calls, datasets
or credentials are needed. The saved example is synthetic: two configurations ×
full/hint, four sheets, four rubric criteria, seed 242, shared string ID `001`.

The notebook imports AP242 helpers, never implements its own mapping or join.
Each run creates a fresh timestamped audit directory via
`src.reporting.new_report_run` (only its artifact directory is created).

## Audience boundary

- Distribute **only** `reviewer/sheet.json`, after checking text for identifying
  details. Do not distribute this notebook, its outputs, or the audit directory.
- Retain `private/packet.json`, `private/mapping.json`, seed and trusted originals
  separately from the reviewer-editable workspace. `private/manifest.json`
  records seed, packet/mapping/input/sheet hashes and coverage.
- Reviewers preserve `review_id`, content, mode and rubric fields, fill all four
  scores according to the included rubric and explicitly declare reviewer,
  reviewer kind and reviewed status. They may reorder rows, but return all rows.
- Coordinator loads the returned JSON and calls `import_blind_ratings` with the
  trusted packet/mapping, `reference_mapping` and actual documented reviewer kind.
  Missing/duplicate IDs, content changes and blank rows are rejected. Keep an
  incomplete return pending; do not synthesize scores to make it importable.

## Fixture boundary

The default notebook intentionally fills and reverses a copied sheet using
`reviewer_kind=fixture`, persists and reloads it, then restores original identities.
Never apply this filling step to real sheets or relabel fixture output as human
or judge. Blank exported sheets and sealed packet remain `not_reviewed`.
Coverage tables/figure count sheets, denominator four at each stage; they do not
measure Tutor quality. No agreement metric is computed. Real human/judge scoring,
agreement and bias assessment remain open (week 5).

UUIDs/seed do not guarantee anonymity; text and full/hint mode remain visible.
Hashes detect corruption, not reviewer authorship or a malicious replacement of
trusted originals. Exporters exclusively create files but are not a multi-file
atomic transaction; verify both exports before distributing.

Checks: `.venv/bin/python -m pytest tests/test_tutor_blind_review_notebook.py tests/test_tutor_blind_review.py`.
