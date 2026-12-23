# Proxy lifecycle — offline acceptance (AP150)

Phạm vi: phần offline của week06:32–35 (POST chat, GET stats, GET health),
không phải nghiệm thu server triển khai hay chất lượng model.

Chạy tại root repo:

```bash
.venv/bin/python -m pytest tests/test_proxy_lifecycle_isolation.py tests/test_proxy_app.py tests/test_proxy_stream_contract.py tests/test_proxy_openai_compat.py
.venv/bin/python -m py_compile proxy/app.py
git diff --check
```

`tests/test_proxy_lifecycle_isolation.py` dùng TestClient in-process, fake pipeline
trả lời xác định và fake store có kiểm tra closed/double-close. Constructor lazy
được thay ở import target; model factory mặc định và transport mạng bị chặn.
Ba biến thể ownership dùng thêm SQLite `:memory:` thật để chứng minh store caller
còn đọc/ghi được sau shutdown (caller tự đóng sau cùng).

Các hợp đồng được khóa:

- App chưa dùng: health/stats không tạo store, pipeline hoặc model client, kể cả
  khi mở lại lifespan chưa có chat.
- Hai app với dependencies riêng nhận chat xen kẽ: stats và pipeline state độc lập.
  Hai app lazy cũng có store/pipeline riêng; shutdown một app không ảnh hưởng app kia.
- Store được cấp qua `store=`, `pipeline.store` hoặc cả hai không bị app đóng.
- App tự tạo store sẽ đóng đúng một lần khi lifespan kết thúc, kể cả caller thoát
  bằng exception; reference cũ không bị dùng lại.
- Mở lại cùng app: health/stats trở về chưa cấu hình, store/pipeline được tạo mới.
  Bốn chat đầu đồng thời ở mỗi một trong hai lifespan chỉ tạo một bộ tài nguyên.
  Barrier/Event có timeout hữu hạn, không sleep-based race và không server/socket.

Không thay HTTP schema, RequestStore hoặc ProxyPipeline. Không gọi API model,
không kiểm catalog, inference hay benchmark live; giá/usage live là unknown.
Không suy ra an toàn cho nhiều lifespan **chồng nhau trên cùng app**, shutdown đang
có request chưa hoàn tất, nhiều process, hoặc lỗi constructor/close; ngoài phạm vi.
