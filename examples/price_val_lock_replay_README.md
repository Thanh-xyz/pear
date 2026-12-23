# AP122 — synthetic val lock / holdout replay

Run offline from the repository root:

```sh
.venv/bin/python -m examples.price_val_lock_replay_offline
.venv/bin/python -m pytest tests/test_price_val_lock_replay_offline.py
```

This closes only the **offline methodological check** for week07.md:29
(Pro price reduced by 50%). It does not establish a research result, change
production thresholds, create a production val_lock, or run benchmark test-once.
No model API, real labels, dataset files, training or random sampling is used.

Four hand-authored synthetic val rows and four synthetic holdout rows have
disjoint string IDs and groups. Scores are stored with row identity, not in an
independent positional array; sorting by ID makes row permutation immaterial.
The selector accepts val only and calls `run_price_sensitivity_ablation` there.
Its JSON lock records the entire fixture, grid, target ratio, multipliers,
policy, selections, fixture/config hashes and a lock checksum. The checksum
detects accidental changes, not adversarial rewriting or authenticated storage.

Replay checks the checksum and split identity, then calls the existing tier
replay helper with exactly one locked tau per multiplier. The policy is Local
if score >= tau, otherwise Flash if score >= tau, otherwise Pro (including
fallback when no score qualifies). It never searches holdout or rechecks its
accuracy to pick a different tau. Per-ID routes are retained for audit.

At synthetic prices Local=0, Flash=3, Pro=4 USD per selected tier, a .95 ratio
to val Pro accuracy selects tau=.5 at multiplier=1 (val accuracy 1, cost 6),
and tau=.7 at multiplier=.5 (val accuracy 1, cost 4). Holdout replay keeps these
taus despite both accuracies falling to .5: costs remain 6 and 4 respectively.
These units are **not provider prices**, API usage estimates or cumulative
cascade billing. No provider pricing or usage is verified; these are unknown.

Infeasible grids or unknown validation costs retain null tau and `unselected`;
there is no fallback. An unknown executed holdout cost retains the locked tau
and yields null total cost / `cost_unknown`; unexecuted costs do not invalidate
realized cost. Accuracy is still reported, not turned into a new selection.
JSON output uses `allow_nan=False` and missing values are null, not zero.
Tests cover hand arithmetic, correctness mutation, val-only selector calls,
permutation/identity, unknown costs, infeasible selection, overlap and tampering.
