# Proxy offline: dữ liệu hoàn toàn synthetic

`offline_proxy.py` inject client generation giả, router hằng (auto → flash),
encoder hash giả và SQLite `:memory:` vào pipeline thật rồi gọi
`proxy.app.create_app(pipeline=..., store=...)`. Không tải model, không dùng
default client factory, không đọc key, không tạo DB bền vững. Import module
không khởi chạy app/server. DB chỉ tạo khi gọi factory và đóng khi hết lifespan.

Output **không phải lời giải toán**, router không phải model được huấn luyện,
encoder không phải semantic embedding. Cache tắt để tránh suy diễn chất lượng
hoặc isolation từ ví dụ này. Forced pro dùng chuỗi C1 một bước synthetic;
đây không phải benchmark chuỗi production. Riêng pro + hint vẫn đi C3-mix theo
pipeline production: fake không trả verdict JSON nên trả thông báo chưa xác
định tính hợp lệ, trace `verify_unknown`, không giả vờ đã verify lời giải.
Usage và giá chưa đo giữ `null`,
không gán thành miễn phí. Có thể inject `client_factory`, `router`, `encoder`
khác bằng keyword; người inject chịu trách nhiệm giữ dependency offline.

## Kiểm in-process, không mở socket

Từ thư mục gốc repo, với dependency đã có trong `.venv`:

```bash
.venv/bin/python -m pytest tests/test_offline_proxy_example.py tests/test_proxy_openai_compat.py
```

Test dùng HTTPX ASGI transport và SDK OpenAI **thật** nếu package `openai`
có sẵn; thiếu SDK thì các ca SDK báo SKIP (không phải bằng chứng SDK pass),
các ca HTTPX vẫn chạy. Không tự cài package. Test chặn kết nối socket/DNS,
không gọi loopback hay model. Transport chỉ truyền request tới app in-process.

## Chạy app (lệnh hướng dẫn, không chạy trong task AP021)

```bash
.venv/bin/python -m uvicorn examples.offline_proxy:create_app --factory --host 127.0.0.1 --port 8000
```

Lệnh này **mở socket local khi người dùng tự chạy**, dù generation vẫn là giả.
Không nhầm với `proxy.app:create_app` hoặc UI `demo/app.py`, những entrypoint
đó không được ví dụ này đổi default thành offline.

### curl (chỉ hướng dẫn, chưa chạy)

```bash
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/stats
curl http://127.0.0.1:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"auto","messages":[{"role":"user","content":"Synthetic question 21"}]}'
```

### SDK qua server local (chỉ hướng dẫn, chưa chạy)

Nếu SDK `openai` đã được cài, giữ nguyên Chat Completions API, chỉ đổi
`base_url` sang proxy; chuỗi `offline-placeholder` là placeholder không bí mật,
không phải key provider. Proxy demo không cung cấp authentication production.

```python
from openai import OpenAI

with OpenAI(base_url="http://127.0.0.1:8000/v1", api_key="offline-placeholder") as client:
    response = client.chat.completions.create(
        model="auto",  # hoặc local / flash / pro để ép tầng
        messages=[{"role": "user", "content": "Synthetic question 21"}],
        extra_body={"mode": "hint"},  # bỏ nếu muốn full
    )
    print(response.choices[0].message.content)
    print(response.usage, response.x_router)
```

Đường API chỉ dùng user message không rỗng cuối cùng, không gửi cả lịch sử
vào generation. `x_router` chứa requested_model, tier, mode, trace và cost.
Streaming/tools không thuộc hợp đồng ví dụ này. Curl live, UI và video vẫn
pending; test synthetic không chứng nhận chất lượng model hoặc giá provider.
