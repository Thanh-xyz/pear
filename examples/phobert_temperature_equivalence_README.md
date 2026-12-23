# Temperature và ngưỡng: kiểm chứng offline R4

Chạy từ repo root:

```bash
.venv/bin/python -m examples.phobert_temperature_equivalence_offline
.venv/bin/python -m pytest tests/test_phobert_temperature_equivalence_offline.py tests/test_phobert_router.py
```

`run_equivalence()` trả bảng pandas 192 dòng: 6 fixture synthetic × 4 temperature
khóa trước (0.5, 1, 2, 4) × 4 tau (0.2, 0.5, 0.7, 0.85) × 2 chế độ.
Bảng có xác suất Local/Flash/Pro, tau gốc/tau áp dụng, temperature, cutoff logit,
số head đủ điều kiện, route và đối chứng giải tích/reference. SHA-256 cấu hình
được tính từ JSON canonical gồm toàn bộ fixture và tham số, không phụ thuộc timing.

Với T > 0 và 0 < tau < 1:

`sigmoid(z/T) >= tau` tương đương `z >= T * log(tau/(1-tau))`.

Ba sigmoid độc lập, **không softmax**, không buộc tổng bằng 1. Router lấy head
đầu tiên đủ ngưỡng theo thứ tự Local → Flash → Pro (cheapest-eligible), không lấy
argmax xác suất. Không head nào đủ điều kiện vẫn fallback Pro; route Pro không
chứng minh Pro vượt ngưỡng.

- `fixed`: giữ nguyên tau khi đổi T; route có thể thay đổi nếu tau khác 0.5.
- `equivalent`: đổi ngưỡng tại T thành
  `sigmoid(T_ref/T * logit(tau))`, với T_ref = 1. Cutoff logit giữ nguyên
  `T_ref * logit(tau)`, nên route khớp reference. Chiều ngược lại, so quyết định
  tại (T, tau) ở reference dùng `sigmoid(T/T_ref * logit(tau))`.
- tau = 0.5: eligibility là `z >= 0`, bất biến với T dương. Fixture z = 0
  kiểm rõ phép so sánh bao gồm dấu bằng; các điểm khác tránh biên làm tròn.

Ví dụ `temperature_route_shift` có logits (0.8, 2, 3): tau = 0.7 cố định
cho Local tại T = 0.5, Flash tại T = 2, fallback Pro tại T = 4. Quy đổi ngưỡng
khôi phục quyết định reference cho mọi T của fixture.

Đây chỉ là **kiểm chứng hợp đồng inference/calibration offline**, không chứng minh
calibration tốt hơn, không ECE/Brier/accuracy thực, không fit temperature hay chọn
threshold triển khai. Không dùng nhãn val/test, không checkpoint, không tải
torch/transformers, không API. Không lặp nhiễu logits AP206 hoặc fit-isolation AP183.
