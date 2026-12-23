# AP403 — giới hạn chiều token ONNX (offline)

Loader ONNX kiểm tra từng tensor được metadata yêu cầu: chiều token phải
không vượt `self.max_length`, trước chuyển dtype và trước `session.run`.
Tokenizer vẫn nhận `truncation=True` và giới hạn cấu hình cũ; guard không
cắt/sửa tensor quá dài mà báo `ValueError` có tên input, chiều thực và giới hạn.

Kiểm thử dùng fixture tokenizer/session giả, chặn mạng và import backend thật:

```bash
.venv/bin/python -m pytest tests/test_phobert_onnx_sequence_limit.py tests/test_phobert_onnx_input_validation.py tests/test_phobert_tokenizer_boundary.py tests/test_phobert_onnx_dtype_contract.py tests/test_phobert_router.py
```

56 trường hợp mới: 32 trường hợp từ chối `max_length+1` (mọi input cùng
shape hoặc chỉ một input, cả metadata đảo thứ tự) và 24 trường
hợp hợp lệ ở `max_length-1`/`max_length`, giữ giá trị, dtype int32/int64
theo tên metadata, thứ tự hàng và batch cuối ngắn.
Giới hạn cấu hình thử là 8 và 11; không thay default hoặc checkpoint/nhãn.

Đây chỉ là bằng chứng đóng phần kiểm giới hạn tensor offline của week04
dòng 26. Chưa nghiệm thu checkpoint thật, xuất checkpoint, chất lượng dự đoán,
latency CPU thật hoặc toàn bộ R4; latency/checkpoint thực tế vẫn `unknown`.
