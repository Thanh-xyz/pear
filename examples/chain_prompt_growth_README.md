# AP344 — audit kích thước prompt offline

Chạy từ root repo, không cần key/tokenizer/network:

```bash
.venv/bin/python -m examples.chain_prompt_growth_offline
.venv/bin/python -m pytest tests/test_chain_prompt_growth_offline.py tests/test_verify_feedback_handoff_offline.py
```

Harness gọi `run_chain` thật, cấu hình **C3-mix**, cùng ngân sách
`max_verify_retries=3`, với client giả ghi prompt ngay tại `generate`.
Không sửa chain, prompt sản xuất, routing hoặc chính sách retry. Bốn lịch
Verify thất bại 0/1/3/3 vòng rồi pass giả; lịch cuối có feedback lặp 80 lần
thay vì 1 lần. Tổng 30 call, gồm đủ Analyze–Solve–Verify–Tutor.

Ledger giữ toàn văn prompt/response, SHA-256 UTF-8, step/tier/attempt,
Unicode characters (`len(str)`, không phải grapheme), UTF-8 bytes và phân rã
question/analysis/solution/feedback/overhead. Marker synthetic định danh
payload; analysis là toàn bộ JSON đã serialize gồm dạng bài, kiến thức,
kế hoạch. Đếm marker trong payload; phần bọc feedback và chỉ dẫn thuộc
overhead. Tìm span trên **prompt thực gửi**, kiểm không trùng/chồng lấn,
không sót marker và cộng từng đơn vị khớp tổng; không đo template chưa render.
Nội dung synthetic có dấu tiếng Việt và `{question}` để kiểm bảo toàn literal.

Đối chứng hai lịch 10 call chỉ đổi độ dài feedback. Input bytes/characters
khác nhau dù call count và telemetry giả bằng nhau: call count không xác
định kích thước đầu vào. Đây không phải khẳng định prompt tăng đơn điệu
giữa các step; feedback của lần trước được thay thế, không tích lũy.

**Không phải phép đo token/giá/latency thật.** Mỗi response giả cung cấp
11 input, 7 output, 2 thinking tokens, USD 0.0003, latency 0.125 s, độc lập
với độ dài; ledger gắn `synthetic_client_fixture`. Không cộng thinking vào
output, không suy token từ byte/character, không tính USD bằng đơn giá.
Các trường `measured_real_*` là null. Khi client giả không có telemetry,
trace và tổng giữ null thay vì 0. Không tokenizer tải mạng, không API.

Test chặn DNS/socket/default client; kiểm dữ kiện, analysis, solution và
feedback đúng attempt, đối soát phân rã/hash, tái lập ledger, phản chứng
payload thiếu/cũ/trùng/chồng lấn. AP323 vẫn giữ nguyên và chạy regression.
Chỉ hoàn tất chuẩn bị audit offline week05 dòng 30/38/44; chưa đọc trace
model thật, chưa xác minh chất lượng sửa lời giải, token hay giá thực tế.
