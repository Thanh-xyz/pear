# AP417 — Hợp đồng tensor inference CPU, chỉ offline

`pytorch` và `pytorch_int8` kiểm output tokenizer trước khi chuyển tensor
đến device và gọi model: bắt buộc `input_ids`; mọi tensor phải nguyên, không
bool, rank 2, đúng batch hiện tại, số token trong `[1, max_length]` và cùng
hình dạng. `input_ids`/`token_type_ids` không âm; `attention_mask`, nếu có,
chỉ chứa 0/1 và mỗi hàng phải có ít nhất một token được attend.

Không ép dtype, không sửa giá trị/thứ tự token và không suy giới hạn vocab
từ metadata chưa đáng tin. Tensor gốc được chuyển tiếp sau kiểm tra; việc
đọc bản CPU qua `numpy()` không thay thế tensor đầu vào. Mask không bắt buộc
khi tokenizer không trả về. Một lần output lỗi không làm hỏng closure đã nạp.

Kiểm tra bằng torch/transformers giả, có chặn import framework thật và mạng:

```bash
.venv/bin/python -m pytest tests/test_phobert_pytorch_input_validation.py tests/test_phobert_tokenizer_boundary.py tests/test_phobert_router.py tests/test_phobert_onnx_input_validation.py
```

Các test bao gồm batch cuối ngắn, cả hai backend, lỗi rồi retry hợp lệ,
giữ dtype/giá trị token và regression ONNX hiện có. Đây chỉ là hợp đồng
offline của tiền xử lý, **chưa chứng nhận checkpoint thật, parity backend,
độ chính xác, lượng tử hóa thật hay latency CPU**. Không thay tokenizer,
trọng số hoặc định nghĩa nhãn routing. Mọi usage/cost live: unknown.
