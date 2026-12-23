# AP203 — Verify observed versus oracle (offline)

Chạy từ repo: `.venv/bin/python -m examples.verify_oracle_control_offline`.
Kiểm: `.venv/bin/python -m pytest tests/test_verify_oracle_control_offline.py`.

Đây là phần **offline** của week05:30 (Verify/retry), :38 (đọc verdict/trace),
:44 (accuracy/cost/latency/vòng Verify). Không đủ đóng mốc 20 câu khó thật.
Không API, không đổi prompt hay chain production, không chọn chain chính.

## Thiết kế đối chứng

Fixture v1 khóa seed 203, câu hỏi cộng synthetic, Analyze, hai lời giải theo
attempt, verdict quan sát, gold chuỗi và correctness của **từng attempt** trước
khi chạy. Hash canonical SHA-256 bao phủ cả fixture; scoring có hash riêng.
C2/C3 đều chạy qua `run_chain` thật với factory giả, retry budget 1.
Hai nhánh dùng cùng tape Solve; factory không đọc feedback để chọn lời giải.
Feedback luôn giữ nguyên, kể cả trường `loi` của verdict chấp nhận. Khác AP179,
không thay cơ chế phản ứng với feedback. Verdict oracle được biên dịch riêng từ
bảng correctness trước execution; nhánh observed không có quyền đọc bảng này.
Mọi khác biệt sau đó là stop/retry/Tutor do Verify gây ra, không là Solve thích
nghi. Attempt chung có ledger Analyze/Solve giống byte-for-byte.

7 ID × 2 config × 2 nhánh = 28 runs, 14 cặp: đúng bị bác rồi sai; sai sửa đúng;
sai được chấp nhận; verdict null; Solve thiếu; Verify lỗi dù JSON có verdict;
và bác bỏ đến hết budget. Với lỗi Verify, đối chứng oracle thay kết quả Verify
bằng verdict hợp lệ; đây là tương phản availability, không phải sai verdict
boolean và được tách riêng qua `unknown_verdict`.

## Đọc bảng

`pairs` ghép ID/config, chứa hai hàng outcome và delta **observed − oracle**.
False accept/reject đếm theo attempt Verify đã chạy có verdict boolean và grade
độc lập. Unknown không là reject. Solve lỗi/thiếu có correctness null, không sai.
`final_solve_correct` chấm lời giải Solve cuối, kể cả khi chưa giao cho Tutor;
`delivered_correct` chỉ có grade khi Verify chấp nhận (không phải chấm sư phạm
Tutor). Retry là số Solve gọi thêm. `events` giữ mẫu số/coverage từng attempt.
Không ép các nhánh chạy tiếp sau khi đã dừng để làm số call bằng nhau.

`cost_usd` và delta giá thực luôn null: chưa biết giá, không miễn phí.
`synthetic_cost_usd` là sensitivity giả định $0.001/call được khóa trong fixture,
không là hóa đơn. Token và latency 0.25 s/call cũng là dữ liệu giả, không đo live.
Trace đối soát call/tier/attempt/text/token/cost/latency, nội dung feedback,
Verify nhận đúng Solve và Tutor chỉ chạy sau verdict chấp nhận không lỗi.

Payload gồm fixture/hash/seed, rows, pairs, full traces và ledger, JSON chuẩn
round-trip không NaN. CLI dùng pandas hiển thị bảng; artifact AP203 lưu JSON,
CSV và báo cáo. Kết quả chỉ kiểm cơ chế synthetic, không ước lượng chất lượng
Verify thật, hiệu ứng nhân quả trên model thật hoặc accuracy trên dữ liệu thật.
