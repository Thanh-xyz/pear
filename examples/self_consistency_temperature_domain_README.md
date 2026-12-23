# AP433 — self-consistency temperature preflight (offline)

Đóng **tiểu mục kiểm miền tham số preflight offline** của ô self-consistency
tuần 4; **không tick toàn ô**. Đây không phải bằng chứng accuracy/latency thật.

`run_self_consistency_cascade` chỉ nhận temperature thuộc `numbers.Real`,
hữu hạn và không âm, không nhận Python/NumPy bool. Giá trị không hợp lệ gây
`ValueError` trước khi gọi generator, kể cả NaN, vô cực hoặc số nguyên quá lớn
không chuyển được sang miền float hữu hạn. `0`, `0.0`, `-0.0` và `0.7` hợp lệ;
tham số được truyền nguyên trạng, không ép kiểu hay thay thế giá trị zero.

Regression dùng generator giả và chặn kết nối mạng, không đọc val/test,
không gọi API. Kiểm đồng thuận local/flash/pro và fallback pro giữ nguyên
số phiếu mặc định `k=3`, `min_votes=2`, thứ tự tầng và đáp án. Không đổi
collector/driver, runtime pins, định nghĩa nhãn hoặc hợp đồng số phiếu AP016.
Metadata giả bị thiếu vẫn là unknown, không biến thành chi phí/latency zero.

Chạy từ thư mục gốc repo:

```bash
.venv/bin/python -m pytest -q tests/test_self_consistency_temperature_domain.py tests/test_cascade_prompt_preflight.py tests/test_self_consistency_outcomes.py
git diff --check
```

Accuracy, latency, usage và chi phí live: **unknown**. Nghiệm thu toàn ô tuần 4
và review độc lập thuộc coordinator; worker không sửa tracking chung.
