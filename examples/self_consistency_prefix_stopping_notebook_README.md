# AP301 — prefix stopping notebook (offline)

Open [the notebook](../notebooks/self_consistency_prefix_stopping_offline.ipynb).
It imports `compare_tape`, `run_example` and `synthetic_tape` from the
[AP295 harness](self_consistency_early_stop_offline.py); production is unchanged.

From repository root:

```sh
.venv/bin/python -m pytest tests/test_self_consistency_prefix_stopping_notebook.py tests/test_self_consistency_early_stop_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/self_consistency_prefix_stopping_offline.ipynb
git diff --check
```

The checked-in notebook includes clean-kernel execution outputs. Tests execute
every code cell in order with socket connections and the default model client
blocked; they verify computed tables and certificates, not only markdown.
No model API, labels, gold, secrets or external data are required.

## Scope

Closes **only the notebook illustration** of week04.md:39 (local k=3, ≥2/3
consensus then escalation) and :44 (cumulative latency); Restart & Run All
addresses the notebook practice from week08.md:33. This does not close the
production/live checklist, replace Flash/Pro, or alter production thresholds.
Unlike AP255 risk–coverage and AP263 normalization, it isolates call savings
and full-k equivalence on identical response tapes.

Five selected tapes (all `not_reviewed`) show early consensus, impossible
local/flash majority, Pro full-k last-response fallback, zero savings and
unknown telemetry. Paired tables include answer, final tier, acceptance,
calls, synthetic USD cost and sequential seconds. Call and decision traces
make the terminal fallback auditable. No figures are used.

Enumeration contains 810 cases across (k,min_votes)=(3,2),(5,3), all equivalent:
9264 full-k calls versus 6751 prefix calls, saving 2513. Synthetic savings are
18.852 USD and 18852 seconds. Denominators and per-configuration totals are
in the saved notebook. This is per-tier exhaustive sequence enumeration, not
the full three-tier Cartesian product or all strict-majority configurations.
The separate four-complete-tape telemetry total excludes the unknown case,
and never imputes missing telemetry as zero.

Fixture SHA-256:
`0b8e509c67a551e4b8ba2c4870fdce9652ce69b958aa74c7d1793277ca450388`.
Enumeration is deterministic; random seed is not applicable. The notebook
also records the harness hash. Consensus is **not correctness**; real accuracy,
deployment cost/latency and token usage remain unknown. Skipping calls may
change provider/RNG state outside the fixed-tape experiment. No deployment
measurement or correctness evidence is claimed.
