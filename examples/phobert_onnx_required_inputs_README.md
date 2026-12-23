# AP434 — ONNX required input semantic preflight

Graph metadata phải khai báo `input_ids`. Danh sách rỗng hoặc chỉ có
`attention_mask`/`token_type_ids` phát sinh `RuntimeError` nêu đường dẫn graph
và thiếu `input_ids`, trước tokenization và `session.run`. Router không publish
callable khi tải lỗi; gọi lại cùng router sau khi metadata hợp lệ sẽ tải lại.
Tokenizer vẫn được khởi tạo local-only trong loader như trước; preflight ngăn
gọi tokenizer để encode, không thay thứ tự khởi tạo tài nguyên.

Không bắt buộc hai input phụ nếu graph không khai báo. Feed chỉ chứa tên graph
khai báo, giữ dtype int32/int64 theo metadata. Không thay hợp đồng tên/dtype,
chính sách checkpoint, threshold hoặc nhãn routing.

Kiểm offline:

```bash
.venv/bin/python -m pytest -q tests/test_phobert_onnx_required_inputs.py tests/test_phobert_onnx_metadata_names.py tests/test_phobert_onnx_dtype_contract.py tests/test_phobert_lazy_load_failures.py
git diff --check
```

13 regression mới dùng fixture tokenizer/session CPU giả có chặn mạng và import
framework thật. Kiểm lỗi lặp hai lần, retry cùng router, input tối thiểu, input
phụ tùy chọn và đủ ba input; đối chiếu cả feed và xác suất.

Phạm vi week04:25–26 chỉ là preflight cấu trúc graph offline. Không tải/kiểm
checkpoint thật, không benchmark CPU/ONNX thật; latency/chất lượng: **unknown**.
Kết quả thực chạy và hash nằm tại
`data/processed/autopilot/20261222-sol2/artifacts/AP434/`.
