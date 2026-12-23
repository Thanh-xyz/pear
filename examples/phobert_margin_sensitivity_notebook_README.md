# AP267 — giao diện sensitivity offline

Mở [notebook 93](../notebooks/93_phobert_margin_sensitivity_offline.ipynb) từ root repo
hoặc `notebooks/`, chọn kernel Python của `.venv`, rồi **Restart Kernel → Run All**.
Notebook gọi `examples.phobert_margin_sensitivity_offline.run_sensitivity` đúng một lần;
không sao chép routing/threshold và không tải model, tokenizer hay dữ liệu mạng.

## Đọc kết quả

- Provenance: seed 206, SHA-256 fixture canonical, `synthetic_logit_sensitivity`,
  `model_inference_measured=false`. Accuracy/latency thật là null, không phải 0.
- Bảng `table`, `details`, `transitions` giữ nguyên schema và giá trị harness AP206.
- Mỗi mức nhiễu có 6 fixtures × 16 paired trials = 96 quyết định / 288 xác suất.
  Bảng transitions đếm cả giữ nguyên và đổi tầng: 0 Local, 1 Flash, 2 Pro.
- Hình trái là % đổi tầng, hình phải là sai lệch xác suất sigmoid (đơn vị 0–1).
  Các mức nhiễu được đặt cách đều theo hạng mục, nhãn là biên độ logit thực.
- Sửa `selected_noise_level` / `selected_baseline_tier` trong cell cuối rồi chạy lại
  **chỉ cell cuối**; `None` chọn tất cả. Bộ lọc cache giữ schema/dtype kể cả rỗng,
  sao chép cả danh sách xác suất để chỉnh view không sửa dữ liệu gốc.
  Bảng mẫu hiển thị tối đa 12 dòng, luôn `not_reviewed`.

Đây là controlled stress cases ghép cặp, không phải dữ liệu độc lập hay benchmark
ONNX/int8/CPU; nhiễu nhỏ đổi tầng sát threshold không chứng minh accuracy giảm.
Chưa đóng CPU/quantization hoặc đánh giá R2/R3 thật trong tuần 4.

## Kiểm thử

```bash
.venv/bin/python -m pytest tests/test_phobert_margin_sensitivity_notebook.py tests/test_phobert_margin_sensitivity_offline.py
git diff --check
```

Test chạy lại notebook từ kernel sạch, chặn socket/DNS, import backend thật và
các phương thức tải checkpoint; kiểm parity pandas, số liệu/mẫu số, trace chuyển
tầng, dữ liệu của biểu đồ, PNG và bộ lọc không làm đổi cache (kể cả nested lists).
Test không ghi đè notebook. Output Run All đã lưu là bằng chứng UI, không phải
human review hay đo inference thật.
