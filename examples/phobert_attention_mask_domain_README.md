# PhoBERT ONNX: miền attention_mask (AP356)

Loader ONNX kiểm các input được graph yêu cầu trước `session.run`:

- Giữ hợp đồng dtype integer (không bool), shape batch × tokens và miền int64.
- Riêng `attention_mask` chỉ nhận phần tử 0/1; mỗi hàng phải có ít nhất một 1.
- Không ép `input_ids` hoặc `token_type_ids` vào miền nhị phân.
- Không sửa mảng tokenizer/caller; lỗi validation không làm hỏng closure đã load.

Kiểm offline từ root repo:

```bash
.venv/bin/python -m pytest tests/test_phobert_attention_mask_domain.py tests/test_phobert_onnx_input_validation.py tests/test_phobert_tokenizer_boundary.py tests/test_phobert_padding_invariance.py
```

Test dùng fake tokenizer/session, chặn mạng và import backend thật bằng fixture
`boundary`. Bao gồm mask -1/2, hàng toàn 0, phục hồi sau lỗi, left/right padding,
batch cuối ngắn, tám integer dtype, mảng read-only và int64 boundary của input khác.

Chỉ đóng phần validation input offline của `docs/templates/weeks/week04.md:26`.
Không chứng minh latency, chất lượng routing hay checkpoint PhoBERT/Kaggle thật;
không tải model, gọi API, đổi checkpoint hoặc chính sách routing.
