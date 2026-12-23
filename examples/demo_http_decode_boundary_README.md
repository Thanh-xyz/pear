# Demo HTTP decode boundary — AP437, tuần 6

Đây là kiểm thử **transport giả offline**, không phải kết nối proxy thật.
Test monkeypatch `httpx.request`, chặn socket/DNS và gọi client mặc định để đi qua
`ProxyDemoClient._http`; không mở server, không đọc key và không gọi API model.

## Hợp đồng

- HTTP thành công nhưng body HTML, rỗng hoặc JSON hỏng → `RuntimeError` với đúng
  thông báo `Phản hồi từ proxy không phải JSON hợp lệ.`
- Chỉ bắt `ValueError` quanh `response.json()`; decoder exception được ẩn khỏi
  traceback hiển thị bằng `from None`. Không ghép body/decoder message vào lỗi công khai.
  Context nội bộ của Python vẫn có thể chứa decoder exception; không serialize
  `__context__`, locals hoặc response body vào UI/log công khai.
- HTTPError giữ thông báo cũ `Không thể hoàn tất yêu cầu tới proxy.`
- JSON hợp lệ nhưng sai envelope tiếp tục do validator `ask` xử lý bằng
  `ValueError`, không đổi thành lỗi decode. Custom transport không đổi.
- Đối chứng GET `/health`, GET `/stats`, POST `/v1/chat/completions` kiểm URL,
  payload, timeout và dữ liệu trả về; lỗi lập trình không bị bắt rộng.
- Marker nhạy cảm là chuỗi giả; test cả marker trong body lẫn decoder message,
  kiểm thông báo công khai và traceback hiển thị không chứa marker.

## Chạy kiểm offline

Từ thư mục gốc repo:

```bash
.venv/bin/python -m pytest tests/test_demo_http_decode_boundary.py tests/test_demo_response_envelope.py tests/test_demo_ui_wiring.py tests/test_demo_numeric_contract.py -q
.venv/bin/python -m py_compile demo/app.py
git diff --check
```

Kết quả chỉ chứng minh hợp đồng xử lý lỗi offline. Chưa kiểm kết nối proxy thật,
demo live, benchmark, trình duyệt thực hoặc video; không đánh dấu các mục đó hoàn thành.
