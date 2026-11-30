# Kế hoạch: chuẩn hóa snapshot, correction và grouped split

> **BẢN LƯU LỊCH SỬ:** giữ nội dung của tài liệu trước khi gom cấu trúc. Không cập nhật tiến độ tại đây; xem [tiến độ chung](../progress.md) và [nhiệm vụ hiện hành](../next-steps.md).

- Ngày / múi giờ: 2026-11-29 / Asia/Ho_Chi_Minh.
- Trạng thái: hoàn thành pipeline offline/version/notebook; nội dung toàn bộ chưa chứng nhận. [Bàn giao](../../2026-11-29/reports/214858-125207-snapshot-normalization.md).
- Tiếp nối: [snapshot nguồn](../../2026-11-29/reports/205413-954326-source-snapshots.md).
- Mục tiêu: reader offline → staging pandas → quyết định có bằng chứng → xử lý trùng/gold xung đột → chọn mẫu/chia theo nhóm → version mới và notebook.
- Input: bốn revision trong `configs/data.yaml`, 24.753 dòng raw. Dataset cũ SHA-256 `03de7a19562a97be1f5752d7464f5663441c3d2cbca560d084b648b7fa5fd8f3` và 28 raw-file hash được giữ trong baseline.
- Run-id: `214858-125207-snapshot-normalization`; artifact riêng `data/processed/audits/2026-11-29/214858-125207-snapshot-normalization/`.

## Trình tự và ownership

| Thứ tự | Công việc / agent | Artifact | Tiêu chí đạt | Trạng thái |
|---|---|---|---|---|
| 1 | source_curator: adapter bốn nguồn | src/data_adapters.py, tests riêng | Đủ raw rows, ID/gold string, hash/provenance, giữ ký hiệu toán | hoàn thành cấu trúc |
| 2 | math_reviewer: đọc độc lập các mẫu nghi lỗi đã biết | quyết định trả coordinator | ID/hash, trước/sau, chứng minh hoặc quarantine | hoàn thành 8 ID có chủ đích |
| 3 | data_engineer: correction/dedup/selection/group split và CLI | src/data_quality.py, scripts/build_dataset.py, tests riêng | Fail closed correction sai hash, không cắt nhóm xuyên split, không ghi đè | hoàn thành, QA read-back |
| 4 | Coordinator: correction/config, reader cho translation sampling | configs/data_corrections.jsonl, scripts/translate_math.py | Dấu vết quyết định; dry-run offline không tải nguồn/API | hoàn thành 7 quyết định, 900 câu dry-run |
| 5 | notebook_analyst + qa_reviewer | notebook và review artifact riêng | Run All sạch, kiểm hình/count/hash; review độc lập code/output | hoàn thành; coordinator chạy notebook 25 cell/2 hình |
| 6 | Coordinator: tích hợp, suite, báo cáo/index/progress | report theo run-id | Accounting, link/hash, git diff --check, giới hạn rõ | hoàn thành, 258 test pass |

Một file có một writer, tối đa ba agent ngoài parent, không spawn tầng sau. Không gọi inference/dịch, đọc key hoặc Git ghi. Tất cả local.

## Quyết định phạm vi

- Staging giữ cả 24.753 dòng. `eligible` chỉ nói qua kiểm cấu trúc; mặc định `not_reviewed`.
- MATH 7.500 dòng vẫn tiếng Anh, chờ dịch; chưa đưa vào bộ câu hỏi tiếng Việt. Mẫu thiếu cấu trúc/hình chưa hỗ trợ vào quarantine có lý do.
- Correction phải khớp ID/revision/hash nội dung và before. Chỉ sửa khi đủ chứng cứ; chưa rõ giữ quarantine. Review của trợ lý được ghi rõ, không coi là người duyệt.
- Xung đột gold xử lý trước quota/split; nhóm trùng giữ chung split. Chỉ bỏ bản trùng xác định bằng khóa chính xác và gold; nhóm gần giống dùng để ngăn leakage, không tự coi là bản sao.
- Quota mục tiêu 900 ViMathQA, 1.000 ViGSM8K và toàn bộ VNHSGE đủ điều kiện. Seed 42; tỷ lệ 0,67/0,165/0,165 có thể lệch do nguyên nhóm.
- Xuất version riêng, không thay `data/processed/dataset.jsonl`. Ghi staging/findings/quarantine/corrections/duplicates/groups/dataset/manifest; phân biệt số findings với số ID.

## Kiểm tra và bàn giao

Test tập trung và toàn suite khi tích hợp; notebook Run All kernel sạch và xem biểu đồ. Đối chiếu accounting, phân bố nguồn/split, hash raw và dataset cũ trước/sau, độc lập kiểm không nhóm xuyên split. Bàn giao report, notebook, version/hash, số sửa/loại/quarantine và phần chưa review. Đây là bản chuẩn bị dữ liệu có trace, chưa chứng nhận chất lượng toán học toàn bộ hoặc nhãn routing/benchmark.

## Kết quả và phần tiếp tục

24.753 dòng staging = 16.910 eligible + 852 quarantine + 204 duplicate + 6.787 deferred. Version mới chọn 2.095 câu (900/1.000/195), train/val/test 1.404/345/346, không nhóm phát hiện xuyên split; 5 fix và 2 quyết định quarantine có bằng chứng. 8.632 findings/7.847 ID gồm 7.500 ghi chú chưa dịch, không phải số câu sai. QA đối chiếu độc lập toàn bộ raw locator/hash và version; notebook Run All sạch 13,640 giây. Raw/legacy hash không đổi, chưa commit. Tiếp tục review 15 nhóm gold xung đột và mẫu theo nguồn, release quarantine có điều kiện, bản dịch MATH/response theo version; chưa chạy API hoặc chốt benchmark.
