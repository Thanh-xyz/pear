# RequestStore text contract — AP545 (offline)

`RequestStore.log_request` validates text before acquiring its write lock or
entering the SQLite transaction:

- `question_hash`: nonblank string; no hash algorithm or length requirement.
- `ts=None`: generate current UTC ISO timestamp. Explicit `ts`: nonblank string,
  stored verbatim; historical timestamps are not parsed or normalized.
- `route_reason`, `error`: string or `None`. Empty strings and whitespace markers
  are preserved, not converted to SQL NULL.
- Wrong types and blank required strings raise `ValueError` with field-only
  messages, without interpolating, stringifying or representing payloads.

Valid strings retain Unicode and surrounding whitespace. SQLite receives no
invalid text binding and cannot silently coerce numeric text-field inputs.
Schema, migrations, pipeline routing and live databases are unchanged.

Run from the repository root, using only temporary SQLite databases:

```bash
.venv/bin/python -m pytest tests/test_proxy_store_text_contract.py tests/test_proxy_store.py tests/test_proxy_store_transaction_failure.py
```

Tests cover rejection before transaction entry, unchanged committed rows,
same-instance recovery, optional markers, historical text and generated UTC.
AP373 remains the separate regression for actual INSERT failures and rollback.
The new basic store test covers persistence and unknown-cost accounting.

This is offline contract hardening, **not** acceptance of a real proxy HTTP/SDK,
live provider inference, production driver, benchmark, or all of week06.
Missing test/README files in the brief are newly created deliverables, not
required missing inputs. Coordinator tracking updates and independent review
remain separate steps.
