# Demo proxy: hợp đồng `base_url` offline (AP550)

`ProxyDemoClient` kiểm cú pháp ngay trong constructor, kể cả khi truyền transport
mock. Không đọc key/env, không phân giải DNS, không tạo HTTP request để kiểm URL.
Chỉ chấp nhận chuỗi URL HTTP/HTTPS tuyệt đối có hostname (localhost, IPv4,
IPv6 trong ngoặc vuông hoặc tên miền IDNA), port hợp lệ nếu có.
Từ chối chuỗi rỗng, whitespace/control, URL tương đối, scheme khác,
credentials, query và fragment (kể cả dấu `?`/`#` rỗng).
Mọi lỗi URL dùng cùng một `ValueError` không chèn URL hay lỗi parser gốc.

```python
from demo import ProxyDemoClient

calls = []
def offline_transport(method, path, payload):
    calls.append((method, path))
    return {"status": "offline-example"}

client = ProxyDemoClient("http://localhost:8000/proxy///", transport=offline_transport)
assert calls == []
assert client.base_url == "http://localhost:8000/proxy"
assert client.get_stats() == {"status": "offline-example"}
assert calls == [("GET", "/stats")]
```

Dấu slash cuối bị bỏ; HTTP mặc định nối nguyên prefix với `/stats`, `/health`
hoặc `/v1/chat/completions`. Ví dụ prefix `/proxy` tạo `/proxy/stats` và
`/proxy/v1/chat/completions`. Không tự thêm/bỏ `/v1` hay chuẩn hóa prefix khác.
Transport tùy chỉnh vẫn nhận path tương đối như trước, không nhận prefix URL.

Tái tạo từ repo root (môi trường `.venv` đã cài dependencies):

```bash
.venv/bin/python -m pytest tests/test_demo_base_url_preflight.py tests/test_demo_client_config_preflight.py tests/test_demo_request_control_preflight.py tests/test_demo_http_decode_boundary.py
git diff --check
```

Đây chỉ là kiểm cấu hình và hồi quy offline bằng mock. Constructor thành công
không chứng minh proxy đang chạy, DNS/TLS/route hoạt động, endpoint có đúng API,
hay quyền truy cập hợp lệ. Không phải kiểm SSRF/allowlist đích. Không chứng nhận
SDK, catalog, inference, benchmark hoặc demo UI/live đã đạt. Kết nối proxy thật
cần hợp đồng live riêng có endpoint/model/dữ liệu và trần chi phí rõ ràng;
usage/cost live chưa đo là `unknown`.
