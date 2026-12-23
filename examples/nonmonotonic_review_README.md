# Offline non-monotonic correctness evidence

Run `.venv/bin/python -m examples.nonmonotonic_review_offline --out <new-directory>`.
Only synthetic data is used. The output is JSON; an existing packet is never
overwritten. Tests run the example in pytest `tmp_path`.

`eval.nonmonotonic_review.build_review_packet(rows)` accepts mappings or a pandas
DataFrame. Supply unique, nonblank **string IDs**, including for nonmatching rows;
leading zeros cannot be recovered from numeric IDs. Missing source is permitted.
All three pairs local–flash, local–pro, flash–pro are independently evaluated by
`analyze_non_monotonicity`. Only jointly observed booleans enter denominators;
unknowns, numeric codes and strings are not False. Zero denominator has null rate.

Each matching case contains ID, ordered pair, source, observed correctness for
all tiers, the overall pair denominator, detached payload, SHA-256 payload hash
and `review_status: not_reviewed`. Source-specific denominators/counts/rates/IDs
are in `summary.by_source`; missing sources use the analyzer's bucket. A single
ID may match multiple pairs, but ID+pair is unique. No sampling is performed.
All input payloads are also retained to make the full denominators reproducible:
these packets may contain sensitive data and must not be published blindly.

Hashes use sorted compact UTF-8 JSON without Unicode escaping. Pandas missing
scalars and NaN normalize to null, numpy scalars to JSON scalars. Infinity and
unsupported types are rejected. Canonical payload edits change their hashes;
JSON key order does not. Hashes check **integrity, not authentication**. Keep a
trusted original separately; a replacement payload can be rehashed by anyone.
Loading/exporting validates by rebuilding the analyzer summary and all cases,
including nonmatching input rows. This preparation-only schema is immutable:
review edits are not supported or interpreted as human review.

This is separate from AP034 under/over-route packets. It never applies review
to gold/routing labels and supplies no mathematical-cause conclusion. Week07:20
still needs authorized inspection of real cases and documented human findings;
successful synthetic tests do not close that analysis.
