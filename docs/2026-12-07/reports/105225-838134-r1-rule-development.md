# ROUTER-01/R1-DEVELOPMENT — DONE scoped train70

- Ngày địa phương/UTC/run-id: 07/12/2026, 10:52:25 / 03:52:25 UTC / `105225-838134-r1-rule-development` (`Asia/Ho_Chi_Minh`).
- Task ID/tuần và phạm vi thực chạy: `ROUTER-01/R1-DEVELOPMENT`, tuần03; triển khai fixed question-text rules và replay trên 70 train IDs / 69 nhóm.
- Trạng thái theo bằng chứng: **PASS — DONE trong phạm vi fixed-rule train70 development**. Không phải nghiệm thu toàn router, heldout benchmark hay production.
- Theo dõi chung: [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [week03](../../templates/weeks/week03.md), [plan](../../templates/plans/r1-rule-development.md).

## Việc đã thực hiện và artifact

Policy R1 v1 được chốt trước khi xem replay metrics. Bốn nhánh theo thứ tự: dấu hiệu nâng cao/toán đặc biệt hoặc LaTeX integral → Pro; lựa chọn A–D/LaTeX command/power marker → Flash; câu plain tối đa 40 whitespace units và 250 Unicode code points → Local; fallback → Flash. `route()` vẫn validate τ nhưng dispatch không phụ thuộc τ; `predict_proba()` từ chối vì chưa có P(correct). Không fit hoặc tune.

Input là dataset V2 SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128` và train70 diagnostic audit SHA256 `374670525687ce9f5694607e6ea0694baf7f5d27f1179c607945dd985cd1f938`. Train split gồm 70 IDs / 69 groups, phân bố nguồn 18/18/17/17. Audit phân tích và measured audit được lưu tại `data/processed/audits/2026-12-07/105225-838134-r1-rule-development/`; CLI và notebook chỉ đọc snapshot/log đã có.

Đã thêm `src/routers/rule.py`, `src/rule_routing.py`, `scripts/audit_rule_router.py`, tests, Notebook40 và plan. Trong lúc xử lý fullsuite, sửa thêm `src/next_run_launcher.py`: `check_stop()` giờ resolve clock mặc định khi được gọi, để fake clock của test có hiệu lực thay vì giữ hàm monotonic tại import. Đây là test defect có sẵn trong commit `f7633ff`, ngoài router; sửa đổi giữ cùng production clock và làm phép thử deterministic.

## Kết quả và kiểm chứng

| Policy | Đúng | Model cost tổng | Mean/câu |
|---|---:|---:|---:|
| R1 fixed rules v1 | 61/70 (87,14%) | $0.01649515 | $0.000235645 |
| B0 always Local | 35/70 (50,00%) | $0 | $0 |
| B1 always Flash | 67/70 (95,71%) | $0.01571869 | $0.0002245527 |
| B2 always Pro | 68/70 (97,14%) | $0.03028029 | $0.0004325756 |

R1 chọn Local/Flash/Pro 11/48/11. Bốn rule lần lượt có 11/35/11/13 câu; số đúng là 10/11, 34/35, 5/11, 12/13. Trên train70 replay này R1 thấp hơn B1 cả accuracy lẫn modeled cost. Giữ v1 cố định và báo kết quả âm tính; không retune sau khi thấy metrics.

Measured router overhead có đủ 70 giá trị theo ID: mean **0,0029506088s**, p50 **0,0029279595s**, p95 **0,0031364353s**. Logged model collection latency chứa limiter/counting/retries; không phải deployment end-to-end latency.

Independent source/actual QA tái dựng rule từ câu hỏi gốc và khớp 70/70 selections, 69 nhóm, 210 response slots, metric B0/B1/B2/R1, nhóm nguồn/rule, 8 CSV và 70 giá trị overhead từng ID. QA kiểm 111 source/config/test freeze pins, drift 0; 7 trực tiếp pin của actual QA còn đúng sau launcher fix. Trong 3.164 protected baseline paths, 3.163 giữ nguyên, không thiếu path; thay đổi duy nhất là launcher clock fix đã nêu. Artifacts: [agent-qa-actual.json](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/agent-qa-actual.json), [code-freeze-final.json](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/code-freeze-final.json), [protected-check.json](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/protected-check.json), [final verification](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/final-verification.json).

Notebook40 đã chạy từ kernel sạch: 7 code cells, 0 lỗi, 9 bảng, 1 hình hai panel, 3,044s. Saved audit và CLI có exact parity dưới network deny; notebook không đo lại latency. Root đã xem static render 1600×7000 và xác nhận bảng/hình không bị cắt. Preview chỉ hiển thị tối đa 12 ID/hash, giữ `not_reviewed`; không lộ full question hoặc gold. [Notebook](../../../notebooks/40_r1_rule_development.ipynb) · [execution](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/notebook-execution.json) · [output review](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/notebook-output-review.json) · [render](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/visual/notebook40-full.png).

Kiểm thử policy mới: 44 PASS; audit logic: 12 PASS. Isolated regression test launcher: 1 PASS sau clock fix. Full pytest cuối: **1,264 PASS / 11,42s**. Sau khi điền report, documentation/navigation suite cuối chạy riêng đạt **17 PASS / 0,18s**. `git diff --check` PASS. Traces ban đầu giữ nguyên: 1,260 PASS/4 FAIL; một recheck 1,263 PASS/1 FAIL; final trace là [pytest-full-final2.json](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/pytest-full-final2.json), docs trace [pytest-documentation-final.json](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/pytest-documentation-final.json). Final `code-freeze-final.json` có 111 pins / 0 drift.

## Lỗi, giới hạn và tác động đã quan sát

Test launcher thất bại trước sửa vì test dùng `monotonic=100`/deadline `9885` nhưng `check_stop` giữ hàm real monotonic đã bind lúc import; host clock `11761` làm dừng với `global_deadline` trước preflight. QA reviewer xác nhận test/module có sẵn ở `f7633ff`, không liên quan R1. Clock fix làm isolated test và fullsuite cuối pass. Một lần recheck khác phát hiện sai relative depth ở hai link artifact tuần03; đã đổi từ `../../data` sang `../../../data` và fullsuite cuối pass.

Các số accuracy/cost chỉ mô tả 70 quan sát train đã dùng trong EDA trước đó; không phải validation độc lập hay bằng chứng generalization. Giá là modeled cost từ response logs, không phải hóa đơn; billed cost và local hardware cost unknown. Collection latency chứa limiter/counting/retries; không phải deployment end-to-end latency. Notebook output/visual QA do coordinator thực hiện, không có reviewer độc lập riêng cho saved notebook; independent QA đã kiểm source và actual replay. Không sửa dataset/gold/label. Không model/API request, generation, training, heldout analysis hoặc Git publication trong đợt này.

## Checkpoint templates và Git

Coordinator cập nhật [templates/README.md](../../templates/README.md), [progress](../../templates/progress.md), [next-steps](../../templates/next-steps.md), [week03](../../templates/weeks/week03.md), plan và report index. Trạng thái task đổi từ IN_PROGRESS sang **DONE scoped — fixed rules/train70**. Mục tiếp theo theo bảng chung vẫn là provider attestation (BLOCKED_EXTERNAL_EVIDENCE); baseline/EDA mở rộng cần responses và labels/admission phù hợp.

`git diff --check`, navigation test và final 111-pin hash check đều PASS. Branch `main` vẫn trỏ cùng commit đã publish PR#8; thay đổi R1 hiện ở working tree local, chưa stage/commit/push/merge theo quy ước hiện tại.
