# Demo ba tab: tích hợp tái tạo offline (AP041)

Từ root repo, dùng môi trường đã cài dependency của project:

```bash
.venv/bin/python -m examples.offline_demo
.venv/bin/python -m pytest tests/test_offline_demo_integration.py tests/test_demo_app.py tests/test_demo_ui_wiring.py tests/test_offline_proxy_example.py
```

Không cần key, model, download, Gradio, uvicorn, cổng mạng hoặc server đang chạy.
Import module chỉ định nghĩa factory; SQLite `:memory:` được tạo khi vào context
và đóng khi thoát, kể cả khi có lỗi. Transport HTTPX ASGI in-process đóng HTTP
client sau từng request; lifespan và asyncio runner được đóng cuối context.
Không gọi factory từ một asyncio loop đang chạy: đây là adapter đồng bộ cho
`ProxyDemoClient`, không phải SDK async. Transport serialize hai nhánh compare
để bảo vệ event loop dùng chung: **không** mô phỏng concurrency/throughput thật.

```python
from examples.offline_demo import create_offline_demo

with create_offline_demo() as client:
    question = "Tính 2 + 3 × 4."
    first = client.ask(question)                       # tab Gia sư, auto/full
    replay = client.ask(question)                      # cached=True
    compared = client.compare_auto_vs_pro(question, mode="hint")
    stats = client.get_stats()                         # tab Thống kê
```

Đường đi thật: `ProxyDemoClient` → adapter HTTP → `ASGITransport` →
`proxy.app.create_app` → `ProxyPipeline` → cache/chain và `RequestStore`.
Không build/launch UI; wiring ba tab đã có test riêng AP029.

## Phạm vi synthetic và cache

- Router luôn chọn flash; generation trả fixture theo prompt Analyze, Solve,
  Verify, Tutor. Analyze/Verify là JSON hợp lệ, **không chứng nhận toán đúng**.
  Pro/hint đi C3-mix; Tutor chỉ chạy sau `hop_le=true`. `verify_passes=False`
  minh họa Verify từ chối, retry hữu hạn và không xuất Tutor hint.
- Auto/flash hint là đường gợi ý trực tiếp của production, **không qua Verify**;
  không được diễn giải mọi hint là đã Verify. Demo client lọc text khỏi trace hint.
- Cache exact-only, không encoder/model embedding và không tuyên bố chất lượng
  semantic cache. Auto cùng mode replay; full/hint tách cache. Forced tier luôn
  chạy lại, không replay.
- **Isolation riêng ví dụ:** production forced request bỏ đọc nhưng vẫn có thể
  ghi cache auto. Dispatcher trong ví dụ dùng hai pipeline thật chung store:
  auto bật cache, forced tắt cache hoàn toàn. Nhờ vậy compare không ghi đè entry
  auto. Đây không phải bằng chứng default production đã cách ly forced writes.
- Usage/cost của generation không biết giữ `null`, không gọi là miễn phí.
  Cache replay có token/cost `0` do production ghi nhận không gọi generation
  ở request đó; không có nghĩa giá provider bằng 0 hay tổng chi phí đã biết.
  Stats vẫn giữ tổng cost/savings `null` nếu có request cost unknown.
- Latency và delta/p50/p95 là overhead Python/ASGI/SQLite của fixture,
  **không phải benchmark model**, không dùng kết luận tiết kiệm/tốc độ.

## Chưa nghiệm thu

UI trình duyệt, video demo, model thật, API live, giá provider, chất lượng lời
giải và latency live vẫn **pending**. Không chạy notebook benchmark AP036,
không đổi ví dụ proxy/SDK AP021 hoặc wiring AP029, không sửa production defaults.
