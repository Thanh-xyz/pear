# Related work: LLM routing and cascades

- Task: `RESEARCH-01` / week 01
- Reviewed: 2026-12-02 (`Asia/Ho_Chi_Minh`)
- Sources: RouteLLM arXiv:2406.18665; FrugalGPT, Transactions on Machine Learning Research, 2024

## RouteLLM

RouteLLM studies a binary, pre-generation decision: given a query, choose a weaker/cheaper or stronger/more expensive model. Its router is trained from pairwise preference data. The paper treats ties as wins for the weaker model, estimates the probability that the strong model wins for a query, then applies a threshold to choose a tier. This is a preference-trained query router; it does not inspect a generated answer before choosing a model.

The paper defines response quality `r` and strong-model call share `c`. Performance gap recovered is `PGR = (r(router) - r(weak)) / (r(strong) - r(weak))`. `APGR` is the area under PGR as the strong-model call share changes, approximated in the paper over ten call-share points. `CPT(x%)` is the minimum strong-model call share needed to reach `x%` PGR. These metrics describe a quality-versus-call-share curve; they are not dollar cost or latency measurements. When weak and strong model quality is equal, PGR's denominator is zero and the metric is undefined.

The paper reports that results depend on query distribution. Arena-only training performed poorly on out-of-distribution MMLU/GSM8K; small benchmark-specific additions improved results. The practical lesson for this project is to fit and calibrate routers on representative training/validation data, then report held-out test results separately. Report actual cost and latency alongside APGR/CPT.

## FrugalGPT

FrugalGPT presents three cost-reduction families: prompt adaptation, LLM approximation (including caching or fine-tuning), and LLM cascades. Its cascade selects an order of models, generates a response, scores that response's quality, and stops when a model-specific threshold is met; otherwise it calls the next model. The paper optimizes the model order and stop thresholds under an average budget. This is an after-generation decision and can pay for multiple sequential calls on one query, so both cost and latency can accumulate.

FrugalGPT is broader than routing: prompt shortening and response reuse are separate mechanisms. Its experiments demonstrate that heterogeneous models can be complementary, including cases where a cheaper model is right and an expensive model is wrong. The reported savings are results on the paper's task/model/provider setup, not a forecast for Vietnamese math. A learned quality scorer also needs labels and validation in the target domain; a confidence score must not be treated as correctness without calibration evidence.

## Fit to this project

The project currently plans three tiers (local, Flash, Pro), logs each tier's answer, and derives a label for the cheapest tier that answers correctly. This is closer to an offline oracle/benchmark target than RouteLLM's pairwise preference target. It also supplies the all-tier responses needed to evaluate non-monotonic cases. Keep missing or invalid responses unknown, and create labels only where all required tier responses are valid.

For the first router baseline, the existing plan's B0–B3 and oracle B* are appropriate. Add a weak/strong view for APGR/CPT only when the selected pair and quality denominator are explicit; for three tiers, state how the middle tier is handled. Thresholds and model order must be selected on validation data, with test data frozen for final evaluation. Report actual token cost, dollar cost when verified, and end-to-end latency; strong-call percentage alone is a proxy.

The project can later compare predictive routing with a cascade. Predictive routing chooses before generation and normally makes one model call. A cascade calls a cheap tier first and may escalate after scoring its answer. The two methods use different information and cost/latency paths, so compare them as distinct systems under the same held-out queries and budget accounting.

## Sources

- Ong et al. (2024), [RouteLLM: Learning to Route LLMs with Preference Data, arXiv:2406.18665](https://arxiv.org/abs/2406.18665), especially §§2–4. [Official code repository](https://github.com/lm-sys/RouteLLM).
- Chen, Zaharia, and Zou (2024), [FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance, TMLR](https://lchen001.github.io/papers/2024_FrugalGPT_TMLR.pdf), especially §§3–5. [arXiv:2305.05176](https://arxiv.org/abs/2305.05176) and [official code repository](https://github.com/stanford-futuredata/FrugalGPT).

Scope note: this is a reading summary of primary sources, not a reimplementation or benchmark. No model was called; API usage and cost were not measured.
