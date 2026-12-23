# AP462 — biên scalar telemetry cascade (offline)

Hoàn thiện phần kế toán latency cộng dồn của `week04:44`: số nguyên hoặc
`Real` gây `OverflowError` khi chuyển sang float được giữ `None` (unknown)
cho đúng trường quan sát. Zero vẫn hợp lệ; bool, chuỗi, NaN, infinity và số
âm không phải số đo hợp lệ. Không thay đáp án, bỏ phiếu, verdict hay chuyển tầng.

Regression dùng generator giả ở mọi vị trí generation/verification, cả chấp
nhận local và chuyển tầng, với `10**10000` và `Fraction` vượt miền float.
Latency thiếu làm tổng latency unknown; `known_latency_s` chỉ cộng phần đã
biết và `unknown_latency_count` đếm lượt thiếu. Cost thiếu vẫn unknown độc lập.
Tổng các thành phần hữu hạn nhưng tràn khi cộng vẫn phải bị từ chối (AP161).

Chạy từ root repo:

```bash
.venv/bin/python -m pytest -q tests/test_cascade_scalar_telemetry_boundary.py tests/test_cascade_result_overflow.py tests/test_cascade_metadata_container.py tests/test_cascade_unknown_usage_cost.py
git diff --check
```

Đây chỉ là kiểm offline/synthetic, **chưa đo latency backend thật** và không
nghiệm thu toàn bộ ô week04:44. Không gọi API, sửa runtime pins, driver hay nhãn.
