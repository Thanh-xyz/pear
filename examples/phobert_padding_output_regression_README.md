# AP626 — Regression HTML padding PhoBERT (offline)

Chạy từ repo bằng:

```bash
.venv/bin/python -m pytest tests/test_phobert_padding_output_regression.py tests/test_phobert_padding_invariance_notebook.py -q
git diff --check
```

Test mới parse từng ô HTML đã lưu và HTML của bản sao notebook chạy kernel sạch.
So khớp theo `(id, condition)`, không theo thứ tự hàng. Oracle riêng đóng băng
4 chuỗi token số, 7 điều kiện, sigmoid ba head độc lập và delta so với solo;
không nhập fixture, expected hay hàm tính score từ helper đang kiểm.

- Saved output: 7 hàng `short`, 6 vị trí token `short/batch4`, 24 cặp delta.
- Kernel sạch: kiểm lại ba bảng trên và render thêm toàn bộ 28 hàng dự đoán
  để kiểm đủ ID/condition, feed, mask, pad positions và score.
- Anchor `short/solo`: logits `[0.3, -0.3, -0.7]`; 16 cặp bất biến;
  đổi pad ID 17 → 97 giữ score; đổi token attended và bỏ qua mask tạo delta.
- Ba negative control trên cả hai nguồn HTML: tráo ID của cặp đối chứng,
  đổi mask hiển thị, đặt delta khác không về 0. Mỗi trường hợp phải bị từ chối.
  Một positive control đảo thứ tự mọi hàng xác nhận ghép bằng khóa.

Bản sao nằm trong bộ nhớ; fixture tạm chỉ ở pytest `tmp_path_factory`.
Không ghi lại notebook/helper/production. Chặn mạng/DNS và import thư viện
model/runtime thật trong kernel kiểm mới; tokenizer và ONNX session vẫn là giả.

Liên quan [week04 dòng 26](../docs/templates/weeks/week04.md#L26): chỉ bổ sung
bằng chứng offline adapter CPU/ONNX cho phần padding/mask. **Không tick toàn ô**.
[Dòng 25](../docs/templates/weeks/week04.md#L25) vẫn cần tokenizer/checkpoint thật.
Không đo latency/câu, ONNX/int8 thật, tách từ hay chất lượng PhoBERT; các giá trị
đó vẫn `unknown`. Bảng lưu chỉ hiển thị 7 hàng short, không tuyên bố có sẵn
28 hàng dự đoán trong notebook gốc. Tất cả dữ liệu synthetic, `not_reviewed`.
