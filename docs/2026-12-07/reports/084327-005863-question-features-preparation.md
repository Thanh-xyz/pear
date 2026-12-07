# ROUTER-01/FEATURES-PREP — DONE trong phạm vi PREP

Ngày 07/12/2026, task tuần03. Run `084327-005863-question-features-preparation`. Đã xây bộ trích xuất text-only và audit dùng chung cho CLI/Notebook39 trên 70 train IDs / 69 nhóm. Dữ liệu val/test không được đọc để tạo hay đánh giá feature.

## Kết quả

- Tạo **22 đặc trưng cố định** chỉ từ nội dung câu hỏi; source, ID, group, gold và label không được truyền vào extractor. Tạo audit cùng 3 CSV cho summary, source counts và giá trị feature.
- Notebook39 clean Run All: **7 code cells, 0 lỗi, 7 bảng**. CLI/shared API exact parity đạt dưới network deny. Static render review ở Chrome headless 1600×6000: các bảng và ví dụ đọc được, không thấy bảng bị cắt hoặc vỡ bố cục.
- QA độc lập PASS, 0 findings; tính lại **1.540 giá trị (70×22)**, 22 summary rows, 4 source rows và 30 upstream pins. Preview giữ `not_reviewed`; trích excerpt tối đa 20 câu không được tính là semantic review.
- Full suite chạy trong phiên này: **1.208 passed / 11,07 giây**; test tài liệu riêng **17 passed / 0,18 giây**. `git diff --check` và `python -m scripts.check_agents` PASS.

## Giới hạn

Các cột là bộ đếm và keyword flags theo spec cố định, chưa chứng minh khả năng dự đoán hoặc độ khó. Chưa fit/tune R1, chưa chạy heldout analysis, chưa lưu model weights. Không model/API call hoặc training mới. Coverage vẫn 70/2.008 train; còn 1.938 train / 493 val / 494 test. Provider attestation vẫn `BLOCKED_EXTERNAL_EVIDENCE`.

## Bằng chứng

[Notebook39](../../../notebooks/39_question_features_preparation.ipynb) · [Feature audit](../../../data/processed/audits/2026-12-07/084327-005863-question-features-preparation/analysis/audit.json) · [QA độc lập](../../../data/processed/audits/2026-12-07/084327-005863-question-features-preparation/agent-qa-final.json) · [Verification](../../../data/processed/audits/2026-12-07/084327-005863-question-features-preparation/verification.json) · [Visual render](../../../data/processed/audits/2026-12-07/084327-005863-question-features-preparation/visual/notebook39-full.png) · [Plan](../../templates/plans/offline-continuation.md).

Templates tuần03 và trạng thái chung đã được cập nhật. Việc publish Git được theo dõi trong report `GIT-06` ở cùng chỉ mục ngày.
