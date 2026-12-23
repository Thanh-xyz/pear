# AP112 — fault injection qua ASGI, chỉ offline

Chạy từ gốc repo:

```sh
.venv/bin/python -m examples.proxy_fault_matrix_offline
.venv/bin/python -m pytest tests/test_proxy_fault_matrix_example.py tests/test_proxy_openai_compat.py
```

Import không tạo app, DB hoặc server. Lúc chạy dùng app và pipeline thật từ
`examples/offline_proxy.py`, SQLite `:memory:`, router/encoder/client giả, cache
tắt như ví dụ nền. Mỗi ca sở hữu app/DB riêng và đóng qua lifespan. Không SDK,
key, API, socket/server, model download, benchmark hoặc test-once. Guard chặn
connect/bind/listen/DNS và default provider factory trong toàn bộ ma trận.

## Ma trận và cách hiểu

| Ca | Hợp đồng đã có | Điều cần kiểm |
|---|---|---|
| Thiếu messages | 422, `detail`, không ghi request | Không completion |
| Model không hợp lệ | 400, `detail`, không ghi request | Không completion |
| Generation có error | Status/envelope unresolved | Không completion thành công; không rò marker |
| Generation thiếu text | Status/envelope unresolved | Không completion thành công |
| Pipeline ném exception | Status/envelope unresolved | Không completion; không rò exception |
| Thành công đối chứng | 200, completion, ghi một request | Nội dung synthetic, không cache |

`expected_existing_contract` chỉ đặt cho ca đã có hợp đồng trong test cũ.
Các ca dependency có `unresolved`, không tự thiết kế OpenAI error envelope hay
chọn status mới. `violations` ghi riêng yêu cầu an toàn chưa đạt; test pass ở đây
chỉ có nghĩa reproducer quan sát đúng, **không phải nghiệm thu an toàn**.

Mỗi ca ghi status, envelope, có/không completion, delta `total_requests`,
`cache_hits`, `unknown_cost_requests`, health sau lỗi và tổng cost. `/stats`
hiện đếm bản ghi SQLite (kể cả error), không cung cấp attempted/succeeded/failed.
Do đó attempt từ harness được ghi riêng; succeeded/failed từ stats là null,
không suy từ HTTP 200 hay coi error là sai toán. Cost không biết giữ null.
Health `ok` chỉ phản ánh handler/config in-process, không phải dependency recovery
hoặc availability production. Cache tắt nên không chứng nhận cache isolation.

## Finding production cần xử lý riêng — BLOCKED phần nghiệm thu lỗi

Đường `solve_cot` nhận generation error hoặc text thiếu vẫn được `_completion`
đóng thành HTTP 200 `chat.completion` (finish_reason stop). Full-mode trace còn
trả error tự do, có thể mang nội dung nhạy cảm. Ca exception pipeline được
Starlette trả plain-text 500 khi `raise_app_exceptions=False`, không phải JSON
OpenAI error. Không thay các hành vi này trong AP112; không sửa proxy/test cũ.
Output ma trận chỉ chứa cờ marker, không lưu raw body/error/trace nhạy cảm.
Coordinator cần giao thay đổi production và định nghĩa accounting/envelope riêng
trước khi đóng week06 dòng 32,34–35. Không chứng nhận curl hay server thật.
