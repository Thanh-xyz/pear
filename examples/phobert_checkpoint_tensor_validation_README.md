# AP351 — Kiểm trọng số checkpoint hoàn toàn offline

`load_notebook_checkpoint` kiểm mọi entry trong `state_dict` bằng `torch.is_tensor`
và `torch.isfinite(...).all().item()` trước khi tạo encoder hoặc gọi
`load_state_dict`. Tensor NaN/+Inf/-Inf bị từ chối ở cả encoder và classifier;
entry không phải tensor bị từ chối, lỗi chỉ chứa tên khóa và lý do, không in giá trị.
Tensor số nguyên hữu hạn (buffer position IDs) vẫn hợp lệ.

Giữ `weights_only=True`, `map_location="cpu"`, strict state loading,
`local_files_only=True`, thứ tự nhãn local/flash/pro và cảnh báo smoke_test.
Không thêm pickle fallback, không tự sửa hoặc thay trọng số lỗi.

Kiểm tra với backend giả, không cần cài torch/transformers/checkpoint:

```bash
.venv/bin/python -m pytest tests/test_phobert_checkpoint_tensor_validation.py
```

Test mới chặn socket connect/connect_ex, create_connection và DNS resolution;
kiểm 9 trường hợp NaN/Inf, 18 entry không phải tensor, 2 checkpoint hợp lệ
(kèm buffer nguyên và cảnh báo smoke), 1 lỗi weights_only không fallback.
Bộ test checkpoint cũ có kiểm numerical tùy chọn, sẽ skip khi thiếu torch.

Phạm vi tuần 4: chỉ đóng kiểm an toàn trọng số của loader offline. Không chứng
nhận huấn luyện PhoBERT thật, xuất checkpoint thật, latency CPU hay simulator.
Tensor layout/backend mà `torch.isfinite` không hỗ trợ vẫn fail-closed bằng lỗi
backend; không có bước bỏ qua kiểm hữu hạn.
