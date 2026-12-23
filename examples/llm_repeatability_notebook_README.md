# AP262 — AP233 replay notebook

Open `notebooks/88_llm_repeatability_offline.ipynb`; Run All from a clean Python kernel.
The notebook calls `examples.llm_judge_repeatability_offline.run_experiment()` exactly once.
Presentation-only helpers in `notebooks/llm_repeatability_view.py` create pandas views and
copy-on-filter selections; all rating, routing and agreement rules remain in AP233/runtime.

The six synthetic IDs × three repeats yield 18 calls and 18 within-ID repeat pairs.
Difficulty agreement is 8/13 valid-rating pairs, excluding 5 invalid-rating pairs;
routing agreement is 15/18 all pairs. Three pairs contain two fallbacks and do not
count as valid difficulty agreement. The all-parse ID has undefined difficulty rate.

Overhead shows known subtotal, strict total and measured-field coverage separately.
Cost metadata is synthetic: known subtotal 0.09 synthetic USD over 15/18 calls,
strict total null. All thinking tokens are unknown, not zero. Latency coverage is
15/18 calls and values are fixture metadata in seconds, not measured timing.
`real_price_usd` and `real_model_repeatability` remain null. Seed 233 denotes fixed
schedule provenance, not RNG sampling. Every selected row defaults to `not_reviewed`.

The grouped chart labels numerator/denominator for difficulty and routing separately;
N/A with zero valid pairs is not an observed zero agreement rate. Filtering cached
records never invokes the router. Output includes prompt, fixture and result hashes.

This closes only the offline UI evidence for week04 lines 31–35. It does not certify
live Flash/local execution, production routing accuracy or model repeatability.
No few-shot order/count, paraphrase, overlap or threshold experiments are repeated.

Checks:
```
.venv/bin/python -m pytest tests/test_llm_repeatability_notebook.py tests/test_llm_judge_repeatability_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/88_llm_repeatability_offline.ipynb --inplace
git diff --check
```
