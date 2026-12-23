# AP673 — fresh-kernel rendered evidence

Run `.venv/bin/python -m pytest tests/test_tutor_hint_disclosure.py tests/test_tutor_hint_disclosure_notebook.py tests/test_tutor_hint_disclosure_rendered_tables.py -q`.

The rendered suite starts two new Python kernels and executes every original code
cell, including export. `REPORT_ROOT` redirects `new_report_run` beneath pytest's
temporary AP673 directory; ordinary interactive Run All keeps the existing default.
No AP404 evidence is overwritten. Network connections are rejected in both kernels.

The default preview contains seven items and three candidate spans. A second kernel
selects unsupported/full (zero items and spans); coverage still refers to all seven
packet items. HTML tables are parsed with the standard-library HTML parser, preserving
string IDs and full hashes. Counts, units, denominators, provenance, Unicode character
slices, UTF-8 byte offsets and literal limitations are compared with JSON exports and
the trusted synthetic packet built with the shared packet API. Negative controls
corrupt count, span and hash cells and must fail validation. The notebook now displays
all columns and full string cells so its actual HTML does not truncate provenance.

This is an offline review **tool** check only: literal candidates are neither rubric
scores nor confirmed pedagogical errors. `1/2` versus `0.5` and `Yes` versus `yes` remain
literal-scanner blind spots, not evidence of safety. All review statuses remain
`not_reviewed`; judge and rubric scoring flags remain false. The week05 Tutor 20-item
evaluation and judge agreement are not performed or completed here. No figures exist
in this notebook; visual evidence consists of tables.
