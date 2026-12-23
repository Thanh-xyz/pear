# AP672 — Regression des tables et figures tied candidates

Run from repository root, without model/API access:

```bash
.venv/bin/python -m pytest tests/test_cache_tied_candidates_offline.py tests/test_cache_tied_candidates_notebook.py tests/test_cache_tied_candidates_rendered_tables.py -q
```

The new suite executes the unchanged AP432 notebook in a fresh Python kernel,
clears saved outputs first, and blocks Python socket connection/DNS calls inside
the kernel. It parses all five actual HTML MIME tables with the standard-library
HTML parser, preserving string IDs/answers. Candidate identity, text, vector,
cosine and review status; 18 semantic observations; six insertion-order detail
rows; 18 policy summary rows; and six public-API exact controls are reconciled
against the existing harness/fixture. Keys include case/theta/insertion order
where applicable. The saved notebook tables are checked separately.

Instrumentation appended only to the test's in-memory notebook reads actual
Matplotlib containers/rectangles after the plot cell. Heights, positions, zero
baselines, theta labels, axes, legend and denominator are compared with the
reconciled production summary, never the reference-abstain policy. Four negative
controls alter a winner/count cell in MIME HTML and require the checker to fail.

`--basetemp=PATH` retains the instrumented executed notebook under that pytest
directory for inspection. No notebook source, cache algorithm, fixture, theta or
tie policy is changed. Tied winners come from the harness on the current platform;
this is synthetic/not_reviewed evidence, not real validation or a stable tie-break
guarantee. Socket guards are an accidental-network regression check, not an OS
network sandbox. No visual-quality certification is claimed by artist checks.
