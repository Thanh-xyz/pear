# AP226 — PhoBERT CPU padding / attention mask regression (offline)

Phạm vi: phần regression của [week04.md:26](../docs/templates/weeks/week04.md#L26)
(CPU inference); không nghiệm thu checkpoint/latency thật hoặc simulator comparison
ở dòng 27.

```bash
.venv/bin/python -m pytest tests/test_phobert_padding_invariance.py tests/test_phobert_tokenizer_boundary.py tests/test_phobert_onnx_input_validation.py
```

Test mới đi qua lazy loader và closure thật của `PhoBERTRouter`, không truyền
`logits_fn`. Fixture kế thừa fake modules và import/network guards từ AP180,
không cần torch/transformers/onnxruntime thật. File ONNX là placeholder tạm,
không tải checkpoint/model và không gọi API.

Tokenizer đặt padding **17**, mask có cả 0/1 khi câu ngắn ghép câu dài.
Backend giả tính ba logits từ `sum(input_ids * attention_mask)`, ghi lại feed;
expected probabilities tính độc lập từ tổng token của chuỗi gốc. Kiểm câu ngắn
một mình / ghép câu dài, cả năm câu với batch size 1/2/3/8, lô cuối ngắn
1 hoặc 2 câu, xác suất và route theo threshold 0.5. Không đổi định nghĩa nhãn.

Negative controls cho từng backend bỏ mask hoặc thay toàn 1 tại consumer giả:
logits và xác suất câu ngắn thay đổi, route đổi từ 1 sang 0; câu dài không padding
giữ nguyên. Cùng fixture, oracle không mask phải thất bại kiểm invariance. Loader
thật bỏ/thay mask cũng bị positive test phát hiện bằng expected scores và feed.

Khác các regression trước:
- **AP180**: feed tokenizer → backend, nhưng padding 0 / logits không đọc mask;
  AP226 bổ sung oracle có phụ thuộc mask, tái dùng guard thay vì lặp harness.
- **AP199**: dtype/range/shape ONNX; AP226 không mở rộng validation đó.
- **AP219**: truncation; ở đây mọi chuỗi dài tối đa 6 token < max_length 8.
- **AP131**: thứ tự batch; AP226 không kiểm permutation.

Đây chỉ là kiểm plumbing và metamorphic invariance bằng backend giả, không phải
parity số học PyTorch/ONNX thật, chất lượng PhoBERT, hay latency CPU thật.
Checkpoint, latency và chi phí thật: **unknown**; cần nghiệm thu riêng.
