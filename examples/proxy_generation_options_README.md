# Generation options: hợp đồng HTTP offline

Proxy tương thích một **tập con** Chat Completions, không phải toàn bộ API
OpenAI. `POST /v1/chat/completions` nhận `model=auto|local|flash|pro`,
`mode=full|hint`, và dùng user message cuối cùng không rỗng làm câu hỏi.
Streaming không được hỗ trợ. Không có thay đổi default generation của client.

`temperature` và `max_tokens` chỉ được **bỏ qua khỏi request hoặc đặt null**.
Giá trị khác null (kể cả `0`) bị từ chối HTTP 400 trước khi khởi tạo pipeline,
router, client, ghi store hay truy cập cache; không được chuyển vào inference.
Kiểu dữ liệu sai có thể bị schema từ chối HTTP 422 trước endpoint.

Ví dụ request không được hỗ trợ:

```json
{"model":"auto","messages":[{"role":"user","content":"Synthetic question"}],"temperature":0.2,"max_tokens":50}
```

Response HTTP 400:

```json
{"detail":"Unsupported generation options: temperature, max_tokens. Omit these fields or set them to null; the proxy uses server-configured generation settings."}
```

Đường dùng hỗ trợ: bỏ cả hai trường (hoặc đặt null); cấu hình generation hiện
hành do server/client quản lý, chưa có override theo HTTP request.

```json
{"model":"auto","mode":"hint","messages":[{"role":"user","content":"Synthetic question"}],"temperature":null,"max_tokens":null}
```

SDK OpenAI giữ dạng `client.chat.completions.create(model="auto",
messages=messages)` với `base_url` trỏ vào proxy; `mode="hint"` là extension
qua `extra_body={"mode": "hint"}`. Không thêm `temperature`/`max_tokens` khác
null. SDK sẽ báo `BadRequestError` khi nhận HTTP 400; body lỗi dùng `detail`
của FastAPI, không cam kết OpenAI error envelope đầy đủ.

Kiểm offline, không khởi chạy server/socket hay gọi API:

```bash
.venv/bin/python -m pytest tests/test_proxy_generation_options.py
```

Tests dùng HTTP ASGI in-process, pipeline giả cho ma trận 4 model × 2 mode ×
4 tổ hợp omit/null; pipeline thật với router/client/encoder offline và memory
store để kiểm side effects/cache. SDK dùng `httpx.ASGITransport` nếu dependency
`openai` đã có, nếu thiếu ghi skip thay vì cài dependency hoặc gọi live.
Đây chỉ đóng hợp đồng offline week06:32/:36 cho hai option này, không xác nhận
inference, giá/usage provider hoặc hỗ trợ mọi generation option OpenAI.
