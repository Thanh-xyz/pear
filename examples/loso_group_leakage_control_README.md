# Synthetic paired LOSO group-purge control (AP232)

Run offline from the repository root:

```bash
.venv/bin/python -m examples.loso_group_leakage_control_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP232
.venv/bin/python -m pytest tests/test_loso_group_leakage_control_offline.py
```

This is a **mechanism demonstration**, not an estimate of the amount or effect of
leakage in repository data. No real data, splits, thresholds, model APIs or gold
labels are used or changed. All outputs, including the standard branch, carry
`synthetic_only=true` and `invalid_for_reporting=true`. Never use the deliberately
leaky control as an official generalization result.

The locked fixture has four invented sources and 36 rows. Each source has six
group fingerprints shared with one partner source and three unique groups.
Classes `1`, `2`, `3` are balanced toy targets, not new routing definitions.
The only classifier feature is a group fingerprint, representing a problem-family
signal that can be memorized; there is no transferable class signal for unseen
groups. This intentionally extreme construction is not intended to model real
text features. Unique question strings represent source variants of a group.

Standard LOSO calls the existing `run_loso_ablation` unchanged: it excludes the
held-out source and purges its groups. The intentionally invalid control excludes
the same source but skips group purging. Both fit a fresh train-only DictVectorizer
and decision-tree classifier per fold (eight fits total) and evaluate exactly the
same held-out IDs. No target is consulted during prediction or feature extraction.
More training rows in the control are a consequence of skipping purge, not a
separately controlled sample-size intervention; this is not a size-matched causal
estimate. There is no tuning or selection of the fixture based on real results.

For the locked fixture, tests require standard accuracy 1/3 and control accuracy
7/9 in every fold (delta 4/9). These are test expectations, **not metric constants
in the experiment**: all metrics are recomputed from actual predictions.
Standard fits 21 rows, with zero shared evaluation groups; control fits 27 rows,
with six leaking groups/six leaking fit rows/six affected evaluation rows per fold.
Fold exposures must not be summed as counts of distinct dataset groups.

`report.json` exports full fit/evaluation rows (ID, source, group, target), actual
fit IDs, purged IDs, leakage counts, fitted tree state and vocabulary, model and
input hashes, predictions, accuracies and ID-keyed paired predictions/deltas.
Hashes use SHA-256 over sorted-key compact UTF-8 JSON (no NaN); rows are sorted by
ID, and the report digest excludes its own field. Evaluation membership is fixed
before either policy runs; evaluation hashes include labels. Changing held-out
labels may change that hash and metrics but not that fold's fitted state or
predictions. Such an intervention legitimately affects other folds' training.
Tests also shuffle rows/use duplicate DataFrame indices, intercept actual fits,
recompute metrics and membership, and forbid network connections. API token usage
and billed cost remain null (unknown/not applicable), not inferred from offline work.
