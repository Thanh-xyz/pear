# AP263 — offline normalization pair trace

Open [`89_consensus_normalization_offline.ipynb`](../notebooks/89_consensus_normalization_offline.ipynb).
The notebook calls AP235's `run_example()` once, then imports presentation helpers
from `notebooks/consensus_normalization_offline.py`. No parser, normalization,
oracle rule or consensus threshold is copied or changed.

## AP6017 — explicit helper-scope exception for AP263

AP263's independent adjudication marked the original delivery **WARN / FIX**:
AP263 itself created `notebooks/consensus_normalization_offline.py` outside its
original write scope. Passing tests do not retroactively authorize that write.
The AP6017 coordinator brief now explicitly includes that exact helper path in
its write scope and requests review/documentation of the exception. This is a
task-specific authorization, not permission to write other notebook helpers.

AP6017 reviewed `build_views` (line 13), `filter_pairs` (line 61), and
`plot_pair_counts` (line 71): presentation of cached harness results, filtering,
and plotting respectively. The helper is retained without code changes;
no normalization rule, gold decision, or assertion is relaxed to close the
scope finding. The reviewed helper SHA-256 is
`96f89f75f08e3eb7c6b3064754b62e9ebb2b0d1fce10281beaece292c7ad1393`.

Evidence and command results are recorded in
[`AP6017/report.md`](../data/processed/autopilot/20261222-sol2/artifacts/AP6017/report.md).
This records the current scope exception without rewriting AP263's historical
scope violation; final acceptance and independent review remain coordinator-owned.

## Read the views

- Provenance includes fixture version, full input SHA-256, k=3, min_votes=2;
  cost_usd and latency_s remain unknown/null.
- Seven scenario summaries, 21 raw votes (including whitespace-preserving repr),
  normalized answers, literal fixture oracle classes, cluster memberships and
  consensus are visible. Null answer probes have no cluster.
- All 21 unordered scenario-local pairs retain both votes' evidence.
  `false_merge`, `false_split`, `excluded_pairs` come directly from AP235's pair
  lists; the complement is `no_finding`, not proof of mathematical correctness.
- The stacked figure uses **pairs** as units, zero baseline, all seven scenarios,
  a legend and N=all/E=eligible denominators. Excluded pairs are separate.
- Edit `scenario_filter` / `finding_filter` in the last code cell and rerun only
  that cell. `None` means all, empty/unknown selectors give no rows. The displayed
  empty example selects false merges in `no_majority`. Filtering only copies
  cached rows; it never calls the harness or majority_consensus again.

## Reproduce

From the repository root (no network/model access needed):

```bash
.venv/bin/python -m pytest tests/test_consensus_normalization_notebook.py tests/test_self_consistency_normalization_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/89_consensus_normalization_offline.ipynb --inplace
git diff --check
```

The notebook also runs from `notebooks/`. Regression tests exercise a clean
kernel and an in-process, network-denied replay with harness/consensus spies;
they compare every pair membership, cluster membership, consensus, summary and
the canonical fixture hash to AP235 and test empty/nonmutating filters.

## Limits

Fixture equivalence is **not mathematical correctness**, human review or a
model benchmark. All rows remain `not_reviewed`; null outputs are excluded,
not incorrect votes or a legitimate cluster. A malformed nonempty response can
survive fallback. This closes only the week04 offline normalization trace;
val/sample-200, live API evaluation and routing decisions remain unverified.
No pinned extractor, gold or shared tracking file is modified.
