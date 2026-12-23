# Offline citation registry (AP369)

Run from repository root:

```sh
.venv/bin/python scripts/check_report_citations.py --registry examples/report_citation_registry_offline.json report/draft.md report/slides_outline.md
```

The optional registry adds identifier reconciliation, not source verification.
Default numeric behavior is retained. Exit codes: 0 = PASS_SUBSET (numeric
subset only), 1 = FAIL, 2 = UNCHECKED. A matched unverified registry identifier
remains UNCHECKED; `source_content_verified` is always false, coverage unknown.

Each entry has a unique nonempty `key`, `aliases` list, `arxiv_ids` list and
`metadata_status: unverified`. The example transcribes report lines 50/58 only;
publication years are null. Do not infer publication year from an arXiv ID or
the report's author-year alias. No paper was fetched or assessed.

Matching is case-sensitive exact alias text within a finite author-year grammar:
single surname, `et al.`, or comma-separated surnames with `và`, `and`, `&`.
No fuzzy matching, author expansion, multiline citation parsing or generalized
bibliography parsing. arXiv supports modern numeric IDs, optional version;
versions reconcile to the base ID. Unsupported syntax remains unchecked when
recognized by the conservative detectors; coverage is not claimed exhaustive.
Unknown author-year/arXiv candidates produce `citation_not_in_registry`.

`registry_matches` records document path, 1-based line, literal citation, kind,
registry key and unverified metadata status. Duplicate aliases/keys or arXiv
base IDs (including across versions) fail the registry; no partial index is
used. Invalid schema also fails, including with an empty document list.

Code fences, comments and indented code are not claims. Inline code is ignored
except a bare arXiv identifier, because the actual report uses that notation.
Markdown links/images and bibliography prose retain existing conservative
handling. Matching two different entries on one prose line is not a claim that
those entries are equivalent. Semantic claim-to-paper alignment is unchecked.
CLI registries must be JSON inside the repo, not hidden/credential paths;
symlinks resolving outside the repo are rejected before reading.
