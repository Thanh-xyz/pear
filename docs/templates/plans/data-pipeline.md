# Pipeline dữ liệu dùng chung

Trạng thái hiện hành xem [progress](../progress.md); task ID/ưu tiên xem [next-steps](../next-steps.md). Cập nhật các view này ngay sau mỗi kết quả mới. [Thiết kế ngày29/11 được lưu](../history/data-pipeline-2026-11-29.md) là lịch sử, không phải trạng thái hiện tại.

## Luồng và cổng nghiệm thu

| Bước | Đầu vào/đầu ra | Cổng kiểm |
|---|---|---|
| Snapshot | Bốn nguồn pinned, raw + manifest/provenance | Count/schema/hash/license; unknown ghi rõ |
| Normalize | Pandas staging giữ mọi dòng/raw locator | ID/gold chuỗi, ký hiệu toán và content hash |
| Review/correction | Quyết định theo ID/revision/hash | Before/after + chứng cứ; chưa rõ quarantine |
| Revalidate | Sửa cấu trúc có quyết định tường minh | Kiểm blocker/đề render/gold; không release tự động |
| Dedup/group | Exact duplicate trace và nhóm ứng viên | Gold mâu thuẫn trước quota; không chọn đại |
| Dịch MATH | Direct assistant hoặc API tùy chọn, EN/VI | Source/translation/review hash, LaTeX/số/điều kiện; self-review tách độc lập |
| Select/split/export | Quota và grouped split, version riêng | Không nhóm phát hiện xuyên split; không ghi đè raw/legacy/version |
| Pilot/labels | Cùng ID/version/hash cho ba tầng | Lỗi/thiếu không gán sai hoặc nhãn3; đủ response mới đặt nhãn |

## Hiện trạng đã có bằng chứng

- Raw24.753 dòng; current version2.996 câu, bốn nguồn với MATH900/900 trong pool đã chốt. Nhãn routing0; semantic quality chưa chứng nhận toàn bộ.
- Registry135 có trace,quarantine838 và1 nhóm gold mơ hồ46/46cm giữ lại. QA120 phân tầng/8 thay thế/2 targeted tách thống kê, không suy tỷ lệ lỗi toàn bộ.
- Version `114217-630176-data-qa-expansion-v2`,quality `snapshot-quality-v3`;Notebook05 clean Run All0 lỗi/visualQA PASS. Notebook04 giữ mốc dịch lịch sử; số liệu/hash/report chuẩn ở progress.
- Source/gold review_status vẫn theo bằng chứng gốc; duyệt bản dịch chỉ nâng translation_review_status, không coi gold đã review.

## Gate đáp án đúng lặp

`gold_choice_text_nonunique` chặn MCQ nếu lựa chọn tại nhãn gold có cùng nội dung với nhãn khác sau NFC/collapse whitespace. Không quy đổi số/đơn vị/biến/dấu; không chặn chỉ vì distractor sai lặp nhau. Sửa gold không được chọn nội dung lặp; `fix_and_revalidate` chỉ bỏ blocker khi choices mới đã hợp lệ và gold duy nhất. Scan16 dòng đầu đều quarantine;205 exact duplicate vẫn xử lý riêng.

Thay correction/gate có thể thay ID/split dù quota không đổi: đợt này8 ra/8 vào,451 ID đổi split so đầu vào. Log benchmark phải pin version/hash; không trộn kết quả giữa versions.

## Giao diện và tái tạo

Dùng notebook trong notebooks/ và logic src/data_adapters.py, src/data_quality.py, src/math_translation.py, scripts/build_dataset.py. Không chạy lại để tạo hoạt động nếu phiên bản/hash không đổi. Tạo version mới khi input/correction/bản dịch thay đổi; report factual theo ngày và cập nhật templates ngay.
