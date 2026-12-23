# AP128 — synthetic validation lock → holdout cache replay

Chạy từ root: `.venv/bin/python -m examples.cache_val_lock_offline`.
Mặc định ghi artifact riêng AP128; nếu `lock.json` đã tồn tại, lệnh từ chối ghi
đè. Muốn chạy lại, gọi `run_example(output_dir=<thư mục mới>)` trong phạm vi
artifact được giao. Không xóa/ghi đè lock để retune theo holdout.

Hai fixture thủ công: validation phép cộng, holdout phép nhân, mỗi tập 6 query
trên 3 nhóm bài riêng. ID/nhóm và SHA-256 nội dung pair nằm trong manifest;
fixture đầy đủ và hash toàn tập được giữ để audit. Đây không phải split dữ
liệu thật hoặc bằng chứng tương đương 100 cặp thật của week05:56.

Chỉ validation gọi evaluator dùng chung với grid cố định θ=(0.90,0.95,0.99),
number guard=(True,False). Điều kiện khả thi: false_hits=0 **và**
wrong_entry_hits=0. Tie-break đã định trước: nhiều correct_entry_hits nhất,
ưu tiên number guard, rồi θ nhỏ nhất. Không dùng latency hay legacy precision
để chọn. Không có cấu hình khả thi → selected=null, không replay/fallback.

Ghi `lock.json` bằng exclusive create **trước** khi gọi holdout evaluator;
đọc lại lock, kiểm hash và từ chối giao ID/nhóm/nội dung pair. Holdout chỉ gọi
evaluator một lần với đúng cấu hình khóa, không sweep hoặc chọn lại. SHA-256
là kiểm tra toàn vẹn, không phải chữ ký hay bảo vệ trước người cố ý viết lại
code/manifest. Test thay nhãn và answer holdout, kiểm lock không thay đổi.

Bảng CSV/JSON giữ wrong_entry_hits và correct_hit_precision cùng mẫu số:
`correct_entry_hits / (correct_entry_hits + wrong_entry_hits + false_hits)`;
không có hit thì null. Legacy precision có thể cao dù hit sai entry và không
được dùng làm kết luận. Hit/miss latency p50/p95 là lookup local một lượt,
không encoder/model/network/end-to-end; nhóm rỗng cho null. Số đo nhỏ, nhiễu,
không chứng nhận latency triển khai hoặc tốc độ sản phẩm.

**Ngưỡng chỉ minh họa synthetic, không phải đề xuất triển khai.** Không sửa
cache/evaluator chung, config production, nhãn/split thật hay ba tầng routing.
Không API/live/thu nhãn. Usage/cost thực tế chưa đo: unknown.
