# AP414 — notebook observation bias (AP214)

Mở `notebooks/nonmonotonic_observation_bias_offline.ipynb`, chọn kernel repo
`.venv` và **Restart Kernel / Run All** từ repo root hoặc `notebooks/`.
Notebook không ghi file khi chạy, không dùng network, ledger, model hoặc nhãn thật.
Logic correctness/mask/helper được import nguyên từ AP214; không sửa harness.

Notebook lưu truth table 8 cấu hình, 24 dòng mask (3 policy × 8), 9 dòng
pair/policy và một biểu đồ. Mọi rate có mẫu số rõ; `no_pro` thiếu toàn bộ
cặp local–Pro nên rate là null. Trên oracle synthetic local đúng–Pro sai là
2/8; cascade chỉ quan sát 2 cặp và thấy 0/2. Đây không phải ước lượng toàn tập.
Đối chứng thay các ô ẩn giữ nguyên payload/helper output nhưng oracle còn 0/8.
Mask cascade dùng stopping correctness lý tưởng, không mô phỏng router biết gold.

JSON MIME output giữ nguyên toàn bộ `run_example()` dưới khóa `harness`, cộng
provenance SHA-256 nguồn/fixture và kiểm input negative control. Không random
sampling (`seed=null`). Mọi trạng thái review vẫn `not_reviewed`, synthetic-only.
Không phải review toán, kết quả held-out hoặc tỷ lệ model thật.

Kiểm từ root:

```bash
.venv/bin/python -m pytest tests/test_nonmonotonic_observation_bias_notebook.py tests/test_nonmonotonic_observation_bias_offline.py
git diff --check
```

Tests chạy kernel mới với socket bị chặn, cấm đọc `data/` và `models/`,
kiểm không import backend nặng, parity output lưu/harness, hash và ngữ nghĩa axes.
Review nguyên nhân non-monotonic trên dữ liệu thật vẫn chưa làm.
