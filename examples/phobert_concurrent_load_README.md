# PhoBERTRouter: khởi tạo đồng thời (AP336)

Mỗi instance có khóa khởi tạo riêng. Request đầu tải backend trong khóa;
request chờ kiểm lại trạng thái sau khi lấy khóa và dùng callable đã công bố.
Chỉ công bố `_logits_fn` sau khi loader trả về thành công. Nếu loader ném lỗi,
khóa tự nhả, lỗi được truyền về request đó; request đang chờ hoặc request sau
có thể thử tải lại. Không cache lỗi, không tự retry vô hạn trong một request.

Khóa không bao quanh inference. Đây **chỉ là an toàn khởi tạo đồng thời**,
không phải cam kết mọi tokenizer/backend/injected callable đều thread-safe.
Không thay public signature, thứ tự batch, shape, policy hoặc threshold.
Các instance khác nhau có thể tải đồng thời; `logits_fn` inject bỏ qua loader.

## Regression offline

```bash
.venv/bin/python -m pytest tests/test_phobert_concurrent_load.py tests/test_phobert_lazy_load_failures.py tests/test_phobert_inference_metamorphic.py tests/test_phobert_router.py -q
```

Tests mới dùng Event/Barrier, khóa quan sát và bộ đếm, không dùng sleep.
Event xác nhận mọi contender đã đến khóa trong khi loader đầu còn bị chặn;
Barrier xác nhận hai instance thực sự có thể cùng khởi tạo. Timeout chỉ là
guard phát hiện deadlock, không là phép đo latency. Fake loader bao phủ nhánh
PyTorch, INT8 và ONNX; network và import backend nặng đều bị chặn.
Test fault chi tiết từng stage vẫn do `test_phobert_lazy_load_failures.py` đảm trách.

Chỉ đóng regression concurrency offline của ô inference CPU tuần 4.
Checkpoint thật, latency thật, memory và thread-safety backend thật chưa kiểm;
các số đo tương ứng là `unknown`. Không dùng test này thay benchmark checkpoint.
