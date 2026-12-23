# AP188 — độ nhạy thứ tự few-shot, chỉ offline

Chạy từ repo root:

```bash
.venv/bin/python examples/llm_fewshot_order_offline.py --output data/processed/autopilot/20261222-sol2/artifacts/AP188/comparison.json
.venv/bin/python -m pytest tests/test_llm_fewshot_order_offline.py
```

Harness gọi **LLMRouter thật**, nhưng client hoàn toàn giả, không cấu hình provider,
không đọc key, không API/download. Sáu ví dụ synthetic gắn train, cân bằng
2 dễ/2 vừa/2 khó; đây không phải dữ liệu train đã review hoặc thay thế AP054.
Giữ nguyên bốn query synthetic, threshold 0.5 và nội dung sáu ví dụ, chỉ đổi
ba thứ tự định trước: original, reversed, rotated. Không tối ưu/chọn thứ tự,
không đọc held-out hoặc gold. Không đổi parser, prompt mặc định hay nhãn/tầng.

Hai luật client đọc JSON rating từ prompt thực do router ghép:

- Control dùng phần tử thứ ba của sáu rating đã sắp tăng, bất biến theo hoán vị.
- Sensitive dùng rating đầu tiên, minh họa một luật phụ thuộc vị trí cố định.
- Query có marker malformed-response trả text không JSON; client-error trả lỗi.
  Cả hai phải fallback Pro (2), không phải nhãn độ khó 3 hoặc model trả lời sai.

Kết quả một chiều query: 24 calls = 2 client × 3 thứ tự × 4 query;
16 cặp so với original, control không chuyển tầng, sensitive có 4 chuyển tầng
(hai query hợp lệ × hai thứ tự khác). Có 12 fallback trong 24 calls.
CLI chạy thêm chiều query đảo (tổng 48 fake calls), ghép bằng ID, kiểm toàn bộ
kết quả bằng nhau. Không dùng vị trí query để chọn response.

JSON có `observations`, `paired` (tầng/fallback/overhead ghép theo ID),
`ledger` (hash prompt, query, rating đã render, response) và `summaries`.
Mỗi lần route có đúng một entry ledger. Token và cost chưa biết là null,
không suy ra miễn phí; latency 0.001 giây là **hằng số mô phỏng**, không phải
latency model hay thời gian ghép prompt đo thật. Hash khóa input và ID theo từng
thứ tự được xuất để audit. Serialization dùng `allow_nan=False`.

Phạm vi đóng: phần **harness kiểm prompt/few-shot week04 dòng 31–34**,
bao gồm ánh xạ difficulty qua router và ghi overhead riêng. Không đóng lượt chạy
validation, không chứng minh model thật nhạy thứ tự, không ước lượng chất lượng
routing, chi phí hoặc overhead model thật. Không sửa checklist/templates;
coordinator quyết định trạng thái sau review độc lập.
