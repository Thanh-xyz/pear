# AP206 — độ nhạy chuyển tầng offline

Liên hệ [week04:26–27](../docs/templates/weeks/week04.md#L26): bổ sung phần
harness offline cho cân nhắc CPU/ONNX/int8 và đánh giá simulator. **Không** tick
nghiệm thu checkpoint PhoBERT CPU hoặc simulator thật; các phần đó vẫn mở.
Không lặp benchmark backend/latency AP071/AP152 hay tensor ONNX AP199.

```bash
.venv/bin/python -m examples.phobert_margin_sensitivity_offline
.venv/bin/python -m pytest tests/test_phobert_margin_sensitivity_offline.py -q
```

Chạy tại root repo. Chỉ dùng `PhoBERTRouter(logits_fn=...)`, tắt word segmentation;
không tải tokenizer/checkpoint, không cần PyTorch/ONNX runtime, không gọi API.
Không ghi file khi chạy CLI: JSON stdout chứa bảng pandas `table`, `details`,
`transitions`, cấu hình và `fixture_sha256` (SHA-256 JSON canonical của fixture,
seed, threshold, temperature, noise protocol và levels).

## Thiết kế khóa trước

- Seed **206**, PCG64; threshold **0.5**, temperature **1.0**, không calibration,
  không chọn threshold/model dựa trên kết quả.
- Sáu fixture: xa ngưỡng, Local sát ngưỡng, Flash sát ngưỡng, đúng ngưỡng,
  nhiều tầng đủ điều kiện, fallback Pro khi không tầng nào đủ điều kiện.
- Điểm là sigmoid độc lập Local/Flash/Pro, **không softmax**, không cần tổng 1.
  Chọn tầng rẻ nhất có `p >= 0.5`, nếu không có thì Pro (index 2).
- Mức nhiễu logit khóa trước: `0, 0.00001, 0.001, 0.01`.
  Tám ma trận magnitude uniform `[0.5,1)` cùng tám đối dấu được nhân mức nhiễu;
  dùng chung hướng qua các mức. Đây là stress test có chủ đích, không phải
  ước lượng phân bố lỗi quantization hoặc các quan sát độc lập ngoài thực tế.
- Mỗi mức: **6 × 16 = 96** quyết định và **288** ô xác suất. `route_changes`
  so với quyết định gốc của cùng fixture, không so hai mức kế tiếp.
  Mean sai lệch tuyệt đối lấy trên tất cả ô; max trên tất cả ô của mức đó.
  Mức 0 phải khôi phục tuyệt đối quyết định/xác suất gốc.

Test đối chiếu scalar sigmoid và oracle chọn tầng độc lập, kiểm dấu `>=`,
fallback, cheapest-vs-argmax, mẫu số, tổng transition và reproducibility.
Ca sát ngưỡng chứng minh sai lệch xác suất nhỏ vẫn có thể đổi tầng; đây chỉ là
rủi ro cần đo lại trên checkpoint và dữ liệu phù hợp. Không có nhãn đúng/sai,
không đo accuracy, tốc độ, RAM, chi phí hoặc chất lượng quantization thật.

Bằng chứng phiên AP206 và hash cụ thể nằm tại
`data/processed/autopilot/20261222-sol2/artifacts/AP206/`.
