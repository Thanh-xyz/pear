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
| Generation có error | 502, `error`, ghi một request | Không completion thành công; không rò marker |
| Generation thiếu text | 502, `error`, ghi một request | Không completion thành công |
| Pipeline ném exception | 502, `error`, không ghi request | Không completion; không rò exception |
| Thành công đối chứng | 200, completion, ghi một request | Nội dung synthetic, không cache |

`expected_existing_contract` bao gồm hợp đồng lỗi đã chốt trong AP6004:
HTTP 502 với object `error` có message cố định, type `upstream_error`, param null,
code `pipeline_failed`. Không trả raw exception, trace hay partial answer.
`violations` vẫn kiểm disclosure và dependency failure bị đóng thành completion.

Mỗi ca ghi status, envelope, có/không completion, delta `total_requests`,
`cache_hits`, `unknown_cost_requests`, health sau lỗi và tổng cost. `/stats`
hiện đếm bản ghi SQLite (kể cả error), không cung cấp attempted/succeeded/failed.
Do đó attempt từ harness được ghi riêng; succeeded/failed từ stats là null,
không suy từ HTTP 200 hay coi error là sai toán. Cost không biết giữ null.
Health `ok` chỉ phản ánh handler/config in-process, không phải dependency recovery
hoặc availability production. Cache tắt nên không chứng nhận cache isolation.

## Phạm vi sửa production AP6004

Generation error/text thiếu bị chặn trước completion. Pipeline gắn lỗi cho text
rỗng trước cache/log; HTTP chặn cả pipeline được inject trả dữ liệu lỗi và exception.
Test cũ kỳ vọng marker leak được thay bằng assertion bắt buộc không leak, không
xóa kiểm safety. Lỗi đã log vẫn được giữ trong accounting; exception trước log
không tạo bản ghi giả.
Output ma trận chỉ chứa cờ marker, không lưu raw body/error/trace nhạy cảm.
Không chứng nhận curl, server thật hay dependency recovery ngoài các ca synthetic.
