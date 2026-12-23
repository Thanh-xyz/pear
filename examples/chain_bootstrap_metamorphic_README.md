# Chain paired bootstrap: offline metamorphic regression (AP182)

Run from the repository root:

```bash
.venv/bin/python -m pytest tests/test_chain_bootstrap_metamorphic.py tests/test_chain_paired_bootstrap.py tests/test_benchmark_paired.py
```

The synthetic fixture in `tests/test_chain_bootstrap_metamorphic.py` has three
split/mode strata (two splits, hint/full), reused verbatim IDs, unequal group
sizes, unmatched IDs on both sides, and separate missing correctness/cost.
No model, source dataset, credential, network, or production evaluator is changed.

Contracts covered:

- Independent fixed-seed row/manifest permutations preserve the entire result,
  including identities, coverage and CI: the current evaluator canonicalizes
  ID and group order.
- ID-only, group-only and combined bijections preserve semantic results after
  identity inversion. CI endpoints are checked against whole-group resampling
  of each transformed input, not against the original realization: renaming
  groups may reorder canonical clusters for the same RNG seed.
- Each eligible cluster contributes **all** of its IDs; estimates are ID-weighted,
  not equal-weight group means. A heterogeneous single-group fixture has a
  degenerate cluster CI and is explicitly distinguished from IID row sampling.
- Changing correctness/cost in another split or mode cannot affect the target.
- Adding unknown correctness/cost leaves eligible counts, estimates and CI
  unchanged, while coverage decreases. In each stratum, five graded pairs give
  accuracy delta 0.4; a different five measured pairs give cost delta USD 1.6.
  After an unknown pair is added, coverage is 5/7 of pairs and 5/9 of union IDs.
  Unknown outcomes are not wrong; missing cost does not become zero, and wholly
  unknown latency means remain null (no latency CI is introduced).

Seeds are fixed (bootstrap 29, 97 replicates; permutation seeds 3/19/71).
Assertions use deterministic references, not probabilistic confidence tests.
These CIs describe synthetic input logs only, not chain superiority, calibration,
or the statistical validity of real-world independence assumptions. The existing
paired suites separately cover errors with measured spend and input validation.
