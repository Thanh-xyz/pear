# AP502 — kiểm cấu hình client demo offline

`ProxyDemoClient` kiểm cấu hình ngay trong constructor trước khi gọi transport/HTTP:

- `timeout_s` nhận `int` hoặc `float` Python hữu hạn, dương; loại bool, chuỗi,
  None, số phức, NaN, infinity, zero và số âm. Giá trị nguyên vượt miền float
  được chuyển thành `ValueError` cấu hình ổn định, không hiển thị giá trị đầu vào.
- Timeout hợp lệ được chuẩn hóa thành float; mặc định vẫn 120 giây.
- `transport` chỉ nhận None hoặc callable. Không đánh giá truthiness; callable
  falsey được giữ nguyên, kể cả khi `__bool__` phát sinh lỗi.
- `transport=None` giữ đường `httpx.request` và base URL mặc định hiện hành.

## Kiểm chứng tái lập

```bash
.venv/bin/python -m pytest tests/test_demo_client_config_preflight.py tests/test_demo_http_decode_boundary.py tests/test_demo_numeric_contract.py tests/test_demo_response_envelope.py -q
git diff --check
```

Test mới dùng spy cho transport, `_http`, `httpx.request` và socket để xác nhận
cấu hình sai bị từ chối trước request. Test đường hợp lệ chạy `ask/get_health`
với transport giả và `httpx.request` mock hoàn toàn; không cần Gradio/server.
Kết quả thực chạy và hash bàn giao nằm trong
`data/processed/autopilot/20261222-sol2/artifacts/AP502/report.md`.

Bằng chứng chỉ đóng phần kiểm cấu hình client **offline** của demo tuần 6.
Không chứng nhận UI/Run All, live API, benchmark hay toàn bộ checkbox demo;
không thay hợp đồng decode/envelope/token usage/message role.
