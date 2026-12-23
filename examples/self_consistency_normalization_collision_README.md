# AP532 — controlled normalization-collision replay

Run offline from the repository root:

```sh
.venv/bin/python -m examples.self_consistency_normalization_collision_offline
.venv/bin/python -m pytest tests/test_self_consistency_normalization_collision_offline.py tests/test_self_consistency_normalization_collision_notebook.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/self_consistency_normalization_collision_offline.ipynb --inplace
```

Notebook: [offline replay](../notebooks/self_consistency_normalization_collision_offline.ipynb).
Harness: [shared logic](self_consistency_normalization_collision_offline.py).

Five hand-authored **synthetic / not_reviewed** cases, each with three fixed responses,
one reference string, ID, provenance, k=3 and min_votes=2. No random sampling occurs;
seed 532 is provenance only. SHA-256 covers the manifest including raw responses,
reference strings, seed and key-contract version. No val/test labels or model clients.

Preserving keys strip surrounding whitespace only. The intentionally unsafe control
retains digits only, erasing minus signs, fraction slashes and set punctuation.
For each case both modes use the **same ordered responses**, k and min_votes. Keys
are reversibly encoded as alphanumeric tokens before calling the existing
`src.routers.cascade.majority_consensus`, avoiding uncontrolled helper normalization.
This is an isolated counterfactual key replay, not actual production extractor behavior.
No extractor, majority policy, thresholds or production files are changed.

The minus, fraction and solution-set witnesses each change escalate → accept
because two distinct content keys merge. `1/2` is not `12`; `{1,2}` is not `{12}`;
`-1` is not `1`. The whitespace control keeps the same decision. A genuine wrong
consensus control shows that agreement alone does not imply correctness. A lossy
winning key is not a mathematical answer: correctness is **unknown/null** for a
mixed-content winning group, not inferred from its normalized reference key.

Tables expose every vote and winning group; max_votes has unit votes per batch
(denominator 3). Collision counts have unit groups, not response rows. There are
no sampled population estimates, accuracy claims or figures needing visual QA.
These are illustrative finite string contracts, **not general mathematical
normalization**, symbolic equivalence or a proposed production replacement.

Unlike AP516, which changes the probability distribution over wrong answer
identities, this experiment never changes a response or its probability: only
the mapping from the same responses to vote keys changes. It does not repeat
container, fallback, semantic-cache or wrong-answer-diversity experiments.

Scope: closes only the offline normalization-safety witness subitem for week04
line 39. It does **not** close the val / 200-question run checkbox, establish real
collision prevalence, measure latency/cost, or certify model performance.
Real response/val acceptance requires a separate class B contract and independent
review. All fixture review statuses remain `not_reviewed`.
