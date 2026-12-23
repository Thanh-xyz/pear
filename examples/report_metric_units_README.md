# Explicit-unit reconciliation (offline, synthetic only)

Run from the repository root:

```bash
.venv/bin/python scripts/check_report_metric_units.py examples/report_metric_units_offline.json
.venv/bin/python -m pytest tests/test_report_metric_units.py
```

Input is a JSON object with `metrics` (identity → dimension) and `comparisons`
(list of `{left, right}`). Each side requires `metric`, `value`, `unit`.
An identity must include whatever scope/aggregation is necessary to distinguish
quantities (e.g. mean versus p95, dataset/version/system); the caller owns this
declaration. The checker cannot validate provenance or registry truth.

Supported dimensions and exact, case-sensitive unit spellings:

| Dimension | Unit | Canonical multiplier |
|---|---|---:|
| duration | s | 1 |
| duration | ms | 0.001 |
| ratio | fraction | 1 |
| ratio | percent | 0.01 |
| cost_per_request | USD/request | 1 |
| cost_per_request | USD_per_1000_requests | 0.001 |
| cost_per_request | USD/1000 requests | 0.001 |

The whitelist is closed; no magnitude-based guessing or cross-dimension
conversion is permitted. Total cost and token pricing are not request pricing.
Values are finite numeric JSON scalars or bare numeric strings (Markdown
wrappers, decimal comma and exponent notation supported via the existing
`parse_markdown_number` parser). Units must stay outside `value`: `95%` is
rejected even when `unit` is percent, preventing hidden unit contradictions.

Output includes canonical values (unknown is null), per-pair status/reason and
counts. Missing/unknown units or metric identities and PENDING/TODO/null values
are `unresolved`; mismatches, incompatible dimensions, invalid values and
NaN/Inf are `FAIL`. Different known identities cannot compare equal.
Nonzero parsed values that become zero during float unit conversion are
rejected as `FAIL` with reason `canonical_underflow` and canonical value null;
they are never accepted as zero or compared equal after that loss of value.
Empty batches are unresolved. Overall PASS requires a nonempty batch with every pair
PASS. CLI exit codes: 0 PASS, 1 FAIL/unresolved, 2 invalid document/read error.
Python API `check_metric_units` allows explicit finite nonnegative tolerances;
defaults are relative 1e-9 and absolute 0 in canonical units, not the old
checker's looser tolerance. A zero absolute default prevents factor-100/1000
unit errors near zero from being accepted merely because their absolute gap
is small. Explicit positive absolute tolerances can mask such errors; callers
opting into them must choose deliberately for rounded values.

The fixture contains only three invented equivalent pairs. Negative controls
and unresolved cases are in the tests. No reports, slides, results, labels or
API settings are modified. This supplements numeric checking (AP166) and
figure metadata checking (AP217); it does not certify all report numbers,
final report acceptance, actual pricing, or held-out measurements.
