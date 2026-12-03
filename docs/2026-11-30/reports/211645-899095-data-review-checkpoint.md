# Báo cáo: checkpoint review DATA-02

- Ngày local/run-id: 2026-11-30 / `211645-899095-data-review-checkpoint`
- Task ID/tuần: DATA-02-IR, tuần1; read-only assistant review theo packet đã pin.
- Trạng thái: PARTIAL — review tiếp tục theo nguồn; findings chưa adjudicate.
- Input: release `153245-747204-data-task-completion`, dataset SHA `8ab2dccc191dd214ec3ddf2104633f5d7198e2d9bfedaf7a3117b7eec550f5c4`, manifest SHA `4a538401df7b464bc9165f03550b239f1cf510731a5f94216113bde6a99ae9e4`.

## Coverage và kết quả sơ bộ

- ViGSM8K: 140/1.000 rows;10 provisional findings. Các ID/hash đã lưu trong checkpoint artifact.
- ViMathQA: 201/900 unique IDs;18 provisional findings. Bao phủ 200 hàng đầu và một finding ID bổ sung ngoài dải;hai finding cũ (test_v1-730/train_v1-28) reviewer không tái xác nhận, parent chưa adjudicate.
- VNHSGE: 70/196 rows;69 đáp án khớp reference,1 nội dung cần kiểm nguồn và3 candidate format/ambiguous-expression issues.
- Tổng32 provisional findings;adjudication pending. Coverage gồm411 ID/hash. 8 targeted MATH ID list chưa tìm thấy nên chưa được review. VNHSGE rows71–80 mới trích câu hỏi,chưa giải/đối chiếu và không tính vào coverage.

Audit artifacts: [checkpoint](../../../data/processed/audits/2026-11-30/211645-899095-data-review-checkpoint/review-checkpoint.json), [coverage ID/hash](../../../data/processed/audits/2026-11-30/211645-899095-data-review-checkpoint/coverage-index.jsonl), [findings](../../../data/processed/audits/2026-11-30/211645-899095-data-review-checkpoint/provisional-findings.jsonl). ID/hash toàn bộ coverage/findings đã kiểm khớp questions-only packet;cross-check các artifact bắt và sửa lỗi chép hash của parent,source/registry/release không đổi.

## Giới hạn và bước tiếp

Review do trợ lý thực hiện,không phải human/statistical review;semantic quality toàn nguồn chưa chứng nhận. Tiếp tục ViGSM8K row141, ViMathQA row201 và VNHSGE row71;VNHSGE rows71–80 phải solve/reference-check lại từ đầu vì chưa được review. Tiếp tục tìm danh sách8 targeted MATH;không tự chọn thay. Sau khi đủ review,adjudicate từng finding,giữ V1 immutable,chỉ build V2 nếu patch có bằng chứng. Notebook10 clean Run All/visual QA và final report còn TODO. Không inference/API/pilot/labels;không stage/commit/push/merge.

## Checkpoint templates và Git

Đã cập nhật progress, next-steps, DATA completion plan, tuần1 và docs/date indexes. `git diff --check`, local link checks và final packet hash validation chạy sau checkpoint;3 đường dẫn artifact trong report ban đầu sai một cấp thư mục và đã sửa trước khi đóng checkpoint. Không rerun pytest vì chưa sửa code/data.
