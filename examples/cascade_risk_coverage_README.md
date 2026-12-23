# Offline cascade selective risk–coverage (AP245)

Run from the repository root:

```sh
.venv/bin/python -m examples.cascade_risk_coverage_offline
.venv/bin/python -m pytest tests/test_cascade_risk_coverage_offline.py
```

The policies `(k, min_votes) = (2,2), (3,2), (3,3)` are locked **before**
evaluation on the same seven synthetic string IDs. Ordered response prefixes,
explicit independent final-answer adjudications and metadata are bound by the
reported SHA-256. No randomness, network, keys, model client, held-out data,
threshold optimization, policy ranking, or production configuration changes.

`compare_policies` requires all three policies and rejects duplicate IDs,
unequal cohorts, wrong run/config/split, orphan observations and stale final
answers. Each policy has its own exact run scope. Missing correctness is legal;
the existing outcome evaluator joins on scope/id/split/k/min_votes, validates
the trace with the existing diagnostics and shares the cascade's vote parser.
There is no second implementation of vote normalization or voting.

## Denominators

Every fraction reports `numerator`, `denominator`, `value` (null for denominator
zero). Let N be all trace IDs, A accepted cheap IDs, K known correctness IDs:

* **cheap_acceptance**: final tier is local/flash **and** consensus exists.
  Neither Pro fallback nor Pro consensus counts as cheap acceptance.
* **acceptance_coverage**: |A| / N, regardless of correctness availability.
* **observed_selective_risk**: incorrect IDs in A / |A ∩ K|. This is observed
  risk only, not an estimate justified for missing outcomes or unseen data.
* **cheap_correctness_coverage**: |A ∩ K| / |A|, exposing the risk denominator.
* **correctness_coverage**: |K| / N across the entire cascade.

An explicit null adjudication and a completely missing observation both remain
unknown, never wrong. Their presence is reported separately from missing
observation count. Consensus can be wrong: ID 002 has a wrong cheap majority
under loose policies. ID 004 falls back at Pro; ID 006 reaches Pro consensus.

## Hand-counted synthetic oracle

| k/min_votes | cheap/N | incorrect/known cheap | known cheap/cheap | known/N | calls | synthetic USD | summed seconds |
|---|---|---|---|---|---|---|---|
| 2/2 | 5/7 | 1/3 | 3/5 | 5/7 | 24 | .474 | 42 |
| 3/2 | 5/7 | 1/3 | 3/5 | 5/7 | 36 | .711 | 63 |
| 3/3 | 4/7 | 0/2 | 2/4 | 5/7 | 42 | 1.041 | 81 |

Higher acceptance coverage here accompanies **higher**, not lower, observed
risk. This is a counterexample, not evidence to deploy the stricter policy:
unknown cheap outcomes remain two per policy and the cohort is fabricated.

Cost and latency include **all invoked calls**, including earlier rejected
tiers and Pro, rather than only accepted requests or final-tier metadata.
Amounts are illustrative synthetic metadata, not verified provider prices,
billing, network measurements or wall-clock latency. If any call lacks a
measurement, its total is null, with known subtotal and unknown call count.
Real benchmarking and deployment decisions remain open and require a separate
authorized protocol. No winner is selected or applied.
