# Proxy: hợp đồng Chat Completions không streaming

Proxy chỉ cung cấp một **subset non-streaming** của định dạng OpenAI Chat
Completions tại `POST /v1/chat/completions`; không tuyên bố tương thích toàn bộ
OpenAI API. Không cung cấp SSE, tools hay authentication production trong hợp
đồng này. Các trường ngoài subset không được bảo đảm hỗ trợ.

## Request hợp lệ

```json
{
  "model": "auto",
  "messages": [{"role": "user", "content": "Synthetic question"}],
  "mode": "full",
  "stream": false
}
```

`stream` có thể bỏ qua (mặc định `false`). Chỉ chấp nhận boolean JSON thật;
`"false"`, `"true"`, `0`, `1`, `null` và các kiểu khác trả HTTP 422, không ép kiểu.
`model` nhận `auto`, `local`, `flash`, `pro`; ba giá trị cuối ép tầng qua
`force_tier`. `mode` nhận `full` hoặc `hint`. Chỉ user message không rỗng cuối
cùng được truyền vào pipeline; không phải API hội thoại giữ toàn bộ lịch sử.
`temperature` và `max_tokens` được nhận nhưng không được chuyển vào pipeline
hiện tại, nên không bảo đảm điều khiển generation.

Response thành công là JSON `object: "chat.completion"`, có `id`, `created`,
`model` (tầng thực chạy), `choices[0].message`, `finish_reason: "stop"`, `usage`
và metadata `x_router`. Usage/cost chưa xác định giữ `null`. Ở hint mode, trace
chỉ giữ metadata công khai theo allowlist, không lộ lời giải nội bộ.

## Streaming bị từ chối trước pipeline

Với cùng request trên nhưng `"stream": true`, HTTP **400** trả JSON:

```json
{"detail":"Streaming is not supported. Omit stream or set stream=false."}
```

Không gọi pipeline, không khởi tạo pipeline mặc định, không thêm request vào
telemetry; không âm thầm trả completion thường thay cho stream. Đây là lỗi
FastAPI với `detail`, không cam kết schema lỗi OpenAI đầy đủ.

## Kiểm offline

```bash
.venv/bin/python -m pytest tests/test_proxy_stream_contract.py tests/test_proxy_app.py tests/test_proxy_openai_compat.py tests/test_proxy_hint_trace.py
```

Các ca streaming dùng TestClient in-process, spy pipeline, SQLite `:memory:` và
chặn transport mạng; không mở server/socket, không cần key. Xem
[ví dụ offline](README.md) cho dữ liệu synthetic. Curl/live SDK, UI và chất
lượng model thực vẫn nằm ngoài bằng chứng của kiểm hợp đồng này.
