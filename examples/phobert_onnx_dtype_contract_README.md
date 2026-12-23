# AP368 — CPU ONNX dtype interoperability (offline)

Phạm vi week04:26: feed theo metadata từng input `tensor(int32)` hoặc
`tensor(int64)`, kể cả hỗn hợp và thứ tự input khác tokenizer. Metadata thiếu
hoặc kiểu khác bị từ chối rõ ràng, không mặc định int64.

Kiểm miền số nguyên của dtype đích **trước cast** tránh wrap/truncate. Vẫn giữ
rejection float/bool/object, shape/rank sai, token ID âm, mask ngoài 0/1 và
hàng mask toàn 0. Các bảo vệ áp dụng cả khi đổi int64 thành int32.

Kiểm offline:

```bash
.venv/bin/python -m pytest tests/test_phobert_router.py tests/test_phobert_tokenizer_boundary.py tests/test_phobert_onnx_input_validation.py tests/test_phobert_attention_mask_domain.py tests/test_phobert_negative_token_ids.py tests/test_phobert_onnx_dtype_contract.py
git diff --check
```

Fake session chỉ chấp nhận `CPUExecutionProvider`; fake tokenizer kiểm
`local_files_only=True`. Fixture chặn network và import framework thật.
Không tải model/tokenizer, không gọi API, không thay checkpoint hay nhãn routing.
Đây chỉ là nghiệm thu interoperability giả lập, không hoàn tất inference PhoBERT
thật của week04:26. Latency PhoBERT thật: **unknown**.

Bằng chứng thực chạy: `data/processed/autopilot/20261222-sol2/artifacts/AP368/`.
