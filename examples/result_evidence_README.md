# Offline result-evidence declaration gate (AP228)

Run from repository root:

```sh
.venv/bin/python scripts/check_result_evidence.py --root . --manifest examples/result_evidence_manifest_offline.json
.venv/bin/python -m pytest tests/test_result_evidence.py tests/test_check_report_numbers.py
```

This checker complements AP166 numeric reconciliation (`check_report_numbers.py`),
AP217 figure/caption checks and AP223 document-link checks. It closes only an
**offline provenance-declaration gate** for week-8 report/README preparation.
It does not replace `PENDING_VAL_RESULT` / `PENDING_TEST_RESULT`, run evaluation,
read report tables, verify numbers, certify held-out scope, or authorize publication.

## Manifest schema v1

JSON object with exactly `version` (integer 1) and `results` (nonempty array).
Duplicate JSON keys are rejected. Each result has exactly these fields:

| Field | Type / values |
| --- | --- |
| `result_id` | Unique nonblank string |
| `artifact_path` | Existing regular file, POSIX relative path under explicit root |
| `split` | `train`, `val`, `test`, `synthetic` |
| `evidence_kind` | `synthetic`, `diagnostic`, `official`, `unknown` |
| `intended_use` | `illustration`, `diagnostic`, `official_heldout` |
| `evidence_refs` | Nonempty array of objects with exactly `role` and `path` |

Reference role is `source`, `review`, or `scope`. Paths follow the artifact path
rules; at least one existing source reference is required. Absolute paths, URLs,
dot/traversal segments, Windows paths, symlinks (including intermediate ones),
credential-like filenames and nonregular files are rejected. Root is an explicit,
trusted local directory (POSIX); do not supply a secret directory as root.
Only manifest contents are read. Referenced files are opened to check type/existence,
not parsed, executed, modified or fetched. No network/API calls occur.

`unknown` or omitted kinds fail closed. Synthetic or diagnostic evidence, and any
train split, cannot be used as `official_heldout`. Official held-out use needs
`official` plus `val`/`test`. A synthetic split cannot declare another kind.
Repeated artifact paths with different split/kind/use are contradictions.
The checker cannot detect a false `test` label without independent evidence.

## Output and limits

- `PASS` / exit 0: consistent **non-official declarations only**.
- `FAIL` / exit 1: malformed, missing, unsafe or inconsistent declarations.
- `UNVERIFIED` / exit 2: otherwise consistent official claims. Missing review/scope
  references explicitly yield unverified findings; even existing references cannot
  certify their contents, independence, approval or held-out scope.

Every finding has a stable traversal-order `id`, `result_id`, `code`, `reason`,
and `severity`. `checked` counts entries, not findings or reviewed experiments.
`official_verification` always remains `not_performed`. Human/independent review
must inspect immutable artifacts, dataset/split provenance and review scope before
any acceptance; this tool deliberately has no switch that promotes metadata to official.

The shipped fixture is a self-contained **synthetic schema demonstration**, not a
metric result: its artifact is the manifest itself and its source is this README.
Tests build temporary artifacts for valid illustrations, synthetic masquerading as
official, train masquerading as held-out, missing evidence, contradictory manifests,
and complete-but-still-unverified official claims. No real report/results are changed.
