# EDA-01-STRUCTURE — EDA cấu trúc dữ liệu offline

- Task/tuần/writer: **EDA-01-STRUCTURE / tuần 02 / coordinator**; không delegate.
- Run `090305-319356-eda-structure-offline`; ngày 03/12/2026, Asia/Ho_Chi_Minh; **DONE — offline**.
- Người dùng chọn chỉ làm offline, chưa gọi API trả phí ngày 03/12. MODEL-01/PILOT-01 live giữ BLOCKED; không gọi lại local smoke.
- Tiếp nối [migration preparation](../../2026-12-02/reports/194328-259319-gemini-migration-preparation.md). [Report đợt này](../../2026-12-03/reports/090305-319356-eda-structure-offline.md) · [Progress](../progress.md) · [Task board](../next-steps.md).

## Input và phạm vi

V2 `150506-226498-data-registry-v2`; dataset SHA `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`, manifest SHA `f08a1749229f7b87e349379cf8948cd7cea7201a6aef366af2e8717c06254359`.

Cơ cấu nguồn/split/answer type, mức MATH, group integrity và độ dài train. Notebook là giao diện chính, dùng chung pandas/CLI. Mẫu chỉ từ train, mặc định not_reviewed. Val/test chỉ thống kê cấu trúc gộp; không xem nội dung/gold để chọn prompt/feature hoặc fit baseline. Whitespace units không phải model tokens. Metadata review không chứng nhận human coverage.

Accuracy/cost/latency, non-monotonicity và phân bố nhãn routing vẫn chưa có quan sát; không tạo labels hoặc response giả. EDA routing tuần 2 vẫn BLOCKED.

| Bước | Công việc | Bằng chứng | Trạng thái |
|---|---|---|---|
| 1 | Đối soát tiến độ, quyết định offline và pin input | session.json, baseline-hashes.json | DONE |
| 2 | Shared EDA, CLI và Notebook01 | summary, 3 PNG, 8 bảng, 2.995 dòng | DONE |
| 3 | Tests, Run All sạch và kiểm hình | 504 PASS; 7 cells/0 errors; visual QA PASS | DONE |
| 4 | Report/templates/hash/link/diff/read-back | 201 protected hashes, 1.024 links/0 broken, diff PASS | DONE |

## Kết quả đã kiểm

2.995 dòng/2.995 IDs/2.932 nhóm; findings 0 records/0 IDs, nhóm xuyên split 0. Train/val/test 2.008/493/494; MATH 225 mỗi level 2–5. Notebook external clean kernel 7 code cells/0 errors/2,329s, 8 bảng HTML/3 embedded figures; socket guard runtime probe và visual QA PASS. Full suite 504 PASS/4,15s. Đây không phải semantic QA hoặc benchmark model mới.

Artifact tại `data/processed/audits/2026-12-03/090305-319356-eda-structure-offline/`; chi tiết receipt và giới hạn trong report. Không stage/commit/push/merge. Bước tiếp theo offline là BASELINE-01-PREP trong next-steps, chưa triển khai đợt này.
