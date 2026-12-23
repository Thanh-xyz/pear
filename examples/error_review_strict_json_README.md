# Strict packet ingestion (AP337, offline)

`eval.error_review.load_review_packet(path)` keeps the `error-review-v1`
schema and export/load/validate API. Every JSONL line and JSON-bearing CSV
cell now rejects duplicate object keys recursively, including equal values,
escaped-equivalent names, and objects nested in source-payload arrays.
`NaN`, `Infinity`, `-Infinity`, and floating-point overflow are rejected while
parsing, before packet validation. No hashes or cases are repaired.

Errors identify a JSONL physical line or a CSV **data record** (metadata is
record 1, first case is record 2) and column. CSV record numbers are not
physical file lines: quoted text may contain newlines. Syntax errors also
include the JSON-local line and column. Duplicate/non-finite diagnostics
intentionally omit keys and values to avoid exposing question text.

Run the synthetic regression checks:

```sh
.venv/bin/python -m pytest tests/test_error_review_strict_json.py tests/test_error_review.py -q
```

Valid input preserves leading-zero string IDs, Vietnamese, LaTeX, and
formula-like text literally. Prefer JSONL for formula-like untrusted text;
literal CSV round-trip is not spreadsheet formula-execution protection.
Export still refuses existing paths. Hashes provide integrity, not identity
authentication: use `validate_reviews(reference, edited)` with a trusted copy.

These checks do not perform or certify the week-7 manual review of 30
under-route and 20 over-route questions. No real labels or packets are read.
