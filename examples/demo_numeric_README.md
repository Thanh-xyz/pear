# Numeric contract của demo client (AP134)

Đây là kiểm phòng vệ client bằng transport giả, **không phải benchmark proxy thật**,
không gọi model/network, không mở UI. Không xác minh giá, usage, latency thực hay
hoàn tất nghiệm thu live tuần 06. Scope: `x_router.cost_usd`, `latency_ms`, `router_ms`
và chênh lệch trong tab Auto/Pro; không sửa trace allowlist hoặc hợp đồng lỗi HTTP.

| Input metadata | Output `ask()` | Badge/metrics |
|---|---|---|
| Thiếu hoặc `null` | `None` | `unknown` |
| `0`, `0.0`, `-0.0` | Giữ giá trị/type | Số zero hợp lệ |
| Built-in `int`/`float` hữu hạn, không âm | Giữ giá trị/type | Số theo đơn vị USD/ms |
| `true`, `false` | `None` | `unknown`, không đổi thành 1/0 |
| Chuỗi, kể cả `"0"`, `"1.25"`, `"NaN"` | `None` | `unknown`, không coercion |
| Số âm (ngoại trừ negative zero) | `None` | `unknown` |
| NaN, +Inf, −Inf | `None` | `unknown` |
| Integer quá lớn để biểu diễn float hữu hạn | `None` | `unknown` |
| List/object hoặc type khác | `None` | `unknown` |

NaN/Inf được đưa trực tiếp qua fake transport để kiểm boundary ngay cả với
response không tuân thủ JSON chuẩn. Metadata gốc không bị mutate. Formatter metrics
cũng kiểm lại ba trường trên khi được gọi trực tiếp.

## So sánh

- Luôn hai request song song, panel Auto trước Pro; mode/model/answer và redaction
  trace giữ nguyên. Chênh lệch = **Pro − Auto**.
- Chỉ tính saving khi cả hai cost hợp lệ. Latency độc lập với cost và ngược lại.
- Pro cost bằng zero: saving tuyệt đối vẫn tính, phần trăm `None` → `unknown`.
- Saving âm hợp lệ giữ dấu; ví dụ Auto=6, Pro=4 → −2 USD, −50%.
- Mỗi kết quả số học phải hữu hạn; tràn → `None`/`unknown`, không hiện nan/inf.
  Phần trăm dùng `(saved / pro) * 100` để tránh tràn trung gian không cần thiết:
  Auto=0, Pro=1e308 → 100%; Auto=1e308, Pro=1e-308 → phần trăm unknown.
- Hai measurement không âm, float hữu hạn không thể gây tràn phép trừ;
  cặp cực trị trái dấu bị chặn ngay ở input. Guard signed vẫn kiểm tính hữu hạn
  của delta. Render USD/ms cho delta cho phép số âm nhưng không cho NaN/Inf.
- Token usage, stats percentages/counts và cấu trúc metadata container không thuộc
  hợp đồng này; không suy rộng kiểm numeric trên sang toàn bộ response proxy.

Chạy offline:

```bash
.venv/bin/python -m pytest tests/test_demo_numeric_contract.py tests/test_demo_app.py tests/test_demo_ui_wiring.py tests/test_demo_hint_trace.py tests/test_demo_tour_offline.py -q
```
