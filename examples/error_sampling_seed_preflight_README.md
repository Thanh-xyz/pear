# Seed preflight cho mẫu review lỗi (AP524)

`eval.error_analysis.sample_error_cases` nhận `seed` là `numbers.Integral`
không âm, trừ `bool` và `numpy.bool_`. Python `int` và NumPy integer cùng giá
trị cho cùng mẫu với cùng dữ liệu/thứ tự đầu vào. Seed được chuyển thành Python
`int` trước khi tạo RNG; không giới hạn uint32, kể cả `2**256 + 123`.

`None`, boolean, số thực (kể cả `42.0`), chuỗi, số âm, `Generator` và
`SeedSequence` bị từ chối bằng `ValueError` có chữ `seed`, trước khi duyệt
rows hoặc phân loại routing. Không dùng entropy ngầm hoặc RNG caller sở hữu.

```python
import numpy as np
from eval.error_analysis import sample_error_cases

rows = [{"id": "001", "predicted_tier": 0, "label": 2}]
assert sample_error_cases(rows, seed=42) == sample_error_cases(rows, seed=np.int64(42))
```

Thuật toán cũ được giữ nguyên: lấy không hoàn lại, mặc định tối đa 30 under-route
và 20 over-route, thiếu thì lấy toàn bộ pool; bản sao đầu ra có
`review_status="not_reviewed"`. Không thay định nghĩa lỗi hoặc phân bổ theo
nguồn của `sample_error_cases_by_source`. Seed cố định không đảm bảo mẫu bất
biến nếu dữ liệu hoặc thứ tự đầu vào thay đổi.

Kiểm bằng dữ liệu tổng hợp, không API hay held-out thật:

```bash
.venv/bin/python -m pytest tests/test_error_sampling_seed_preflight.py tests/test_error_review.py tests/test_error_review_sampling.py -q
```

Đây chỉ là chuẩn bị mẫu tái lập cho tuần 7, **không** hoàn tất review tay 30/20
câu, không chứng nhận chất lượng dataset và không đổi gold/split/threshold.
