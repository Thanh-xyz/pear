# R1 rule router — train70 development

- Task `ROUTER-01/R1-DEVELOPMENT`, tuần03, 07/12/2026 Asia/Ho_Chi_Minh; **DONE scoped** after actual QA, Notebook40, visual review, tests and final integrity checks.
- Tiếp nối simulator/features PREP và PR#8; user yêu cầu tiếp task kế tiếp.
- Phạm vi: triển khai R1 fixed hand rules chỉ từ question text, replay train70/69 groups bằng logs đã pin, notebook40 và QA. Không fit/tune model, không đọc heldout để chỉnh luật, không API/generation hoặc thay gold/labels/dataset. Đợt này chỉ local; không Git ghi.
- Input: train70 diagnostic audit SHA256 `374670525687ce9f5694607e6ea0694baf7f5d27f1179c607945dd985cd1f938`, dataset V2 SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`; upstream pins phải khớp. Artifact run `105225-838134-r1-rule-development`.

## Decision record

**Evidence:** `src/routers/base.py:Router` định nghĩa scores là P(correct) từng tier; `ConstantRouter` override route và từ chối fake probabilities. `src/features.py` cung cấp 22 fixed text-only features; `eval/simulate.py` đo route theo từng câu và giữ missing telemetry unknown. Notebook37 chỉ cung cấp qualitative observations, chưa chứng minh feature predictive.

**Assumption:** có thể dùng các dấu hiệu câu hỏi làm heuristic khởi đầu cho R1 trong train development; chưa có chứng cứ calibration hoặc generalization.

**Các phương án:** (1) fixed dispatch với rule attribution, compatible simulator qua override route; ít phức tạp, không cần giả scores. (2) gán heuristic scores rồi sweep τ: dễ có curve nhưng scores chưa là xác suất đúng nên không chọn. (3) fit tree tối đa depth4: cần protocol huấn luyện và validation riêng, ưu tiên notebook Kaggle theo yêu cầu, chưa là task đợt này.

**Quyết định:** (1), freeze rule v1 trước khi xem replay metrics, không retune sau khi nhìn kết quả đợt này. Route độc lập τ (vẫn validate τ); predict_proba từ chối. Thứ tự: advanced keyword (proof/extremum/integral/logarithm/probability/combinatorics/complex/pyramid) hoặc LaTeX integral → Pro; labeled options hoặc LaTeX command hoặc power marker → Flash; câu không dấu hiệu trên, <=40 whitespace units và <=250 Unicode chars → Local; còn lại → Flash. Cutoff là giả định heuristic cố định, không phải empirical optimum. Threshold sweep của policy cố định không được coi là confidence curve.

## Ownership và checks

Worker model_engineer chỉ ghi `src/routers/rule.py`, `tests/test_rule_router.py`; không ghi init/shared source. Root owns `src/rule_routing.py`, `scripts/audit_rule_router.py`, `tests/test_rule_routing.py`, report/tracking. Notebook analyst sở hữu `notebooks/40_r1_rule_development.ipynb`; chỉ author sau API freeze. QA reviewer read-only source/synthetic/actual/saved output, chỉ ghi artifact QA được giao. Các agent đọc AGENTS/WORKFLOW/AGENT_TEAM/templates/week03 và role TOML, không spawn thêm; không revert edits của nhau.

Rule API: `RuleRouter.explain(questions)` trả list dict `rule_id`, `tier_index`, `tier`; `rule_spec()` trả deep-copy JSON spec với version/order/limits; route dùng cùng decisions. Root audit tạo summary R1/B0/B1/B2 cùng scope, by-rule/source, routes/ID/question hashes, spec/code/input hashes; mọi cost là modeled, bill unknown. Measured per-question overhead một lần riêng, deterministic unmeasured audit phải CLI exact parity dưới network deny. Không lấy train accuracy làm heldout score.

## Nghiệm thu

Meaningful synthetic branch/boundary/error tests; full suite sau codefreeze; actual train70 replay/completeness/source/rule totals; independent QA; Notebook40 clean Run All/saved output/CLI parity/network deny; static visual review; protected hash/link/diff/readback. Report và templates cập nhật mỗi kết quả. R1-tree, R2/R3, heldout và provider attestation giữ mở.

## Closeout

**Status: DONE scoped — fixed heuristic development on train70 only.** 61/70 correct; B1 Flash is 67/70 with lower modeled total cost, so R1v1 is retained as a negative development result without retuning. Independent source/actual QA, clean Notebook40 Run All, root saved-output/visual review, 1,264-test full suite, final 111 source pins/0 drift, link and diff checks all PASS. R1-tree, R2/R3, Pareto, heldout and provider attestation remain outside this task.
