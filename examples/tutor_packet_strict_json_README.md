# Tutor packet: strict offline JSON ingestion

`load_tutor_review_packet` rejects duplicate object keys recursively (including
equal values and escaped spellings), nonstandard `NaN`/`Infinity`/`-Infinity`,
and floating-point overflow such as `1e999` before packet validation. Failures
raise `ValueError`; callers must not continue to agreement with rejected input.
Finite numbers still proceed to the unchanged packet schema/hash validator.

Run the synthetic offline checks:

```sh
.venv/bin/python -m pytest tests/test_tutor_review_packet.py tests/test_tutor_packet_strict_json.py
```

Valid UTF-8 packets retain literal string IDs such as `001`, both `full`/`hint`
modes, hashes, content, and `not_reviewed` status across export/load/export.
These checks cover ingestion only: no model API, human rating, judge rating, or
real agreement result is produced. Hashes detect changes, not authenticity;
keep a trusted original as described in the packet module.
