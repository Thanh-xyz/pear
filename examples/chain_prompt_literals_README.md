# AP153 — Giữ nguyên văn bản khi ghép prompt chain

`run_chain` thay các slot đã biết trên **template gốc trong một lượt**.
Không quét lại question, analysis, solution hoặc feedback vừa chèn, kể cả
khi chúng chứa `{analysis}`, `{solution}`, `{feedback_block}`, `{mode}`.
JSON, LaTeX và backslash được giữ nguyên; không dùng `str.format` trên template.
Các vị trí slot lặp lại trên template đều nhận giá trị, không nội suy đệ quy.

Tái hiện/kiểm hồi quy offline từ thư mục repo:

```sh
.venv/bin/python -m pytest tests/test_chain_prompt_literals.py -q
```

Client giả ghi toàn bộ prompt và kiểm từng prompt, C2-mix retry,
C3/C3-mix hint/full, thứ tự bước/tier/attempt, verdict và telemetry.
Có cả dữ liệu bình thường và chuỗi placeholder/JSON/LaTeX tổng hợp.
Không gọi API; fixture không phải nghiệm thu chất lượng Analyze–Solve–Verify–Tutor.
**Bảo toàn văn bản không phải cơ chế chống prompt injection**: nội dung đầu vào
vẫn có thể chứa chỉ dẫn gây nhiễu cho model; thay đổi này không đánh giá hay lọc chúng.
