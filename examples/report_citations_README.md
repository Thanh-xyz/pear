# Citation key structural check — AP249

## Syntax reconnaissance before implementation

Read-only inspection of `report/draft.md` and `report/slides_outline.md` found
no machine-readable citation marker/bibliography convention and no bibliography
section. The draft uses prose such as `Ong et al. (2024)` (line 50),
`Chen, Zaharia và Zou (2024)` (line 58), and inline-code arXiv identifiers.
Slides mention research by name in prose. These cannot safely be joined to keys.
`[PENDING_*]` are result placeholders, not references. Reports were not changed.

Consequently this tool reports **UNCHECKED**, not “citations complete”, for the
current reports. The numeric subset below is a fixture demonstration only:
it does not impose a new formatting contract. Coordinator/researcher must decide
the eventual bibliography convention and review primary sources separately.

## Invocation (offline, read-only)

```bash
.venv/bin/python scripts/check_report_citations.py
.venv/bin/python scripts/check_report_citations.py --repo-root . report/draft.md
.venv/bin/python -m pytest tests/test_report_citations.py
```

JSON is printed to stdout; no report is rewritten and no network is used.
Exit codes: `0` = PASS_SUBSET, `1` = structural/input error, `2` = UNCHECKED.
An empty input list to the Python function is also UNCHECKED.
Each source has a byte SHA-256 and line-numbered findings. Keys are local to
each document: a definition in the draft does not silently resolve a slide key.

## Illustrative supported subset, not observed report syntax

```markdown
An assertion [1], repeated use [1], and a missing key [2].

## Tài liệu tham khảo
[1] Bibliographic text, not validated by this checker.
- [1] Duplicate definition.
- [3] An unused entry.
```

Supported: positive integer `[N]` markers, standalone `[N] text` or bullet
`- [N] text` definitions within an ATX heading named `Tài liệu tham khảo`,
`References`, or `Bibliography` (case-insensitive; optional numeric prefix).
The bibliography ends at an equal/higher-level heading. Repeated marker use is
valid; duplicate definitions are errors. Missing definitions are errors; unused
definitions are separate advisory findings, not evidence of a false source.
Ordinary headings outside the bibliography are scanned for citations, including
a heading that ends the bibliography. Non-structural headings inside the
bibliography are reported as unparsed bibliography lines, not silently skipped.

## Honest limits

Backtick/tilde fenced code, inline code and HTML comments are excluded; an
unclosed fence/comment is UNCHECKED. Citation-like indented blocks are unparsed.
Markdown links/images are skipped (AP223 handles paths/anchors); reference-link
definitions outside a bibliography are UNCHECKED, not bibliography entries.
Pandoc `[@key]`, LaTeX citation commands, numeric groups/ranges and some
author/year mentions are flagged as unsupported. Other prose citations, naked
identifiers/URLs, footnotes, custom HTML, nested Markdown and multi-line entries
are **not exhaustively detected**. Setext/custom bibliography headings are not
supported. Numeric math may be ambiguous; review findings manually.

`coverage` is always `null`; no 100% coverage is asserted even for PASS_SUBSET.
Unsupported bibliography lines and missing marker/section yield UNCHECKED.
Matching keys do not prove source existence, URL accessibility, authorship,
publication year, entailment, or correctness. This is a structural gate preparing
primary-source review, distinct from AP223 path/anchor checks and AP228 result
provenance. Do not close week07/week08 source-review requirements from this alone.
