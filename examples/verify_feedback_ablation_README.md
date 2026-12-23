# AP179 — cơ chế feedback Verify, chỉ synthetic/offline

Chạy từ repo: `.venv/bin/python -m examples.verify_feedback_ablation_offline`.
Kiểm: `.venv/bin/python -m pytest tests/test_verify_feedback_ablation_offline.py`.

Thí nghiệm gọi **runtime `run_chain` hiện có**, không sửa evaluator, chain hoặc prompt.
Ba ID cố định được ghép cặp trên C2/C2-mix, cùng câu hỏi, retry tối đa 1,
hai nhánh `responsive` và `ignore_feedback`: tổng 12 lượt chain/52 call giả.
Nhánh control vẫn nhận chính xác lỗi ở prompt Solve tiếp theo nhưng cố ý không sửa.

| Ca | Verify đầu | Responsive | Negative control | Call/nhánh/config |
|---|---|---|---|---|
| repair | false + lỗi cụ thể | 5 → 6, đúng | 5 → 5, sai | 5 |
| stubborn | false + lỗi cụ thể | 7 → 7, sai | 7 → 7, sai | 5 |
| unknown | null | giữ 9, không retry | giữ 9, không retry | 3 |

Transport dùng quy tắc ID + nội dung prompt đã viết trước chạy. Responsive
chỉ đổi đáp án nếu đúng nội dung feedback xuất hiện; gọi lần hai đơn thuần
không đủ. Bảng `GOLD` độc lập dùng so exact string synthetic. Test thay bảng
chấm để chứng minh trace/verdict không phụ thuộc scorer. Không chọn output sau
khi thấy kết quả. Fixture/hash và scoring hash được xuất riêng.

Ledger lưu đầy đủ prompt/response/tier; đối chiếu trace/attempt/tổng call,
feedback vắng ở Solve đầu và xuất hiện đúng một lần ở Solve kế tiếp, Verify
nhận đúng lời giải vừa sinh. C2-mix chỉ đổi tier Analyze/Verify sang flash;
Solve luôn pro. Usage và latency là số giả khóa trước, không đo tốc độ thực;
cost và giá thực unknown (`null`), không gán bằng 0.

Kết quả phân biệt rõ **phát hiện lỗi**, **chuyển feedback**, **sửa đúng**.
Đây là kiểm cơ chế week05 dòng 30 và bằng chứng đọc trace dòng 38, không phải
ước lượng lợi ích của feedback trên model thật. Control thay hành vi client,
không loại feedback khỏi prompt: không suy hiệu quả nhân quả trên model thật,
không kết luận C2-mix tốt/rẻ hơn C2, không tuyên bố hoàn tất thí nghiệm thật.
Không có network, model API, dữ liệu thu nhãn, thay gold/ngưỡng của project.
