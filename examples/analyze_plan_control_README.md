# AP193 — đối chứng nội dung Analyze → Solve (offline)

Chạy từ root repo, không cần key, không gọi API:

```bash
.venv/bin/python -m examples.analyze_plan_control_offline
.venv/bin/python -m pytest tests/test_analyze_plan_control_offline.py -q
```

## Thiết kế khóa trước khi chạy

`fixed_fixture()` có 4 câu cộng synthetic với ID chuỗi cố định, mỗi câu chạy
`run_chain` thật ở C2 và C2-mix, mỗi cấu hình chạy ba điều kiện: useful, neutral,
wrong. Chỉ `ke_hoach` thay đổi; `dang_bai`, `kien_thuc`, đề, solve_tier=pro,
aux_tier=flash và max_verify_retries=1 giữ nguyên. Analyze luôn xuất đúng ba
trường schema, kể cả khi kế hoạch sai về toán.

Factory chỉ nhận analysis JSON, không nhận ID, condition, gold hay kết quả chạy.
Solve tách đề và JSON analysis từ **prompt thực nhận**: kế hoạch cộng cho a+b;
kế hoạch trung tính đọc lại cho a (fallback cố ý chưa hoàn chỉnh); kế hoạch sai
cho a-b. Đây là ba luật nhân tạo được công khai, không phải hành vi model được
đo. Không huấn luyện hoặc điều chỉnh luật theo correctness.

Verify khóa lịch `[false, true]` cho mọi câu/điều kiện/cấu hình. Phản hồi lần 1
cố định, không chứa đáp án; retry Solve vẫn áp dụng cùng luật kế hoạch, không
dùng feedback để đổi phép tính. Có đúng 5 call/run: Analyze, Solve1, Verify1,
Solve2, Verify2. C2 dùng pro cho cả ba bước; C2-mix dùng flash cho Analyze/Verify
và pro cho Solve. Verify pass không đồng nghĩa đáp án đúng.

## Đối soát và bảng ghép cặp

`reconcile()` kiểm từng ledger call với trace về step/tier/attempt/text/error,
JSON Analyze, JSON kế hoạch thực trong cả hai prompt Solve, feedback retry,
solution thực trong Verify, lịch verdict và tổng telemetry. Ledger lưu prompt
đầy đủ vì trace production không lưu prompt. Token input/output 11/7 mỗi call
là fixture nhân tạo (55/35 mỗi run), không phải tokenization thực tế.
Thinking tokens, cost và latency chưa đo giữ `null`; giá thật unknown.

`run_example()` trả `rows` (24 hàng dài), `paired_rows` (8 hàng ID × config),
`runs` (ledger + trace), hash fixture và hash bảng chấm độc lập. Bảng ghép cặp
giữ đề/ID và từng condition có calls, verify_outcomes, answer, correct riêng.
Chấm gold sau khi chain hoàn tất: useful 8/8, neutral 0/8, wrong 0/8 theo các
luật cố ý đã định nghĩa. Cả 24 run vẫn Verify pass. Đây không phải accuracy
của model thật. Test đảo thứ tự cả ba điều kiện và đổi kế hoạch trên cùng đề;
test chặn default client và socket để bảo đảm offline.

## Phạm vi kết luận

Đây là **đối chứng truyền nội dung kế hoạch**, không phải ablation bỏ Analyze:
cả ba nhánh đều có Analyze và cùng ngân sách/cấu hình Verify. Kết quả cho thấy
đường truyền hiện tại đưa kế hoạch vào Solve và client giả có thể sử dụng nó;
không chứng minh Analyze có lợi cho model thật, Verify có năng lực hay đạt chất
lượng triển khai. Không sửa production chain/prompt/config, không thay nhãn routing.

Đề xuất coordinator chỉ ghi hoàn tất phần kiểm **offline** của ô Analyze/Solve
tuần 05 sau review độc lập; không tick chạy thật hoặc chất lượng model thật.
