# Train-size seed preflight (AP496)

Đây là kiểm hợp đồng **synthetic/offline**, không phải learning curve chính thức
và không cung cấp kết luận AUC/APGR trên dữ liệu thật. Không gọi API/model,
không sửa seed, threshold hay kết quả đã chốt.

`eval.ablation.run_train_size_ablation(..., seed=42)` chỉ nhận số nguyên Python
hoặc NumPy không âm; chuẩn hóa chính xác sang `int`. `0` hợp lệ. Không áp trần
32-bit của estimator lên RNG: `2**80` và `np.uint64(2**64 - 1)` cũng hợp lệ.
Boolean (kể cả NumPy), số thực, chuỗi, `None`, mảng, `Generator`, `SeedSequence`
và `RandomState` đều gây `ValueError` chứa `seed` trước khi tạo RNG, gọi factory,
fit hoặc evaluator. Validation seed chạy ngay đầu hàm.

Seed chỉ điều khiển lấy mẫu **thành viên nhóm**: cùng seed giữ nguyên prefix
nhóm lồng nhau của thuật toán cũ và bất biến khi hoán vị dòng. Thứ tự/index
dòng được chuyển nguyên vào fit, nên không hứa tính bất biến dự đoán của router
nhạy thứ tự. Caller chịu trách nhiệm seed riêng cho router stochastic.

Chạy từ thư mục gốc repo:

```bash
.venv/bin/python -m pytest tests/test_train_size_seed_preflight.py tests/test_ablation.py tests/test_train_size_row_order_invariance.py
```

Fixture mới có 20 nhóm train (kích thước không đều), một nhóm evaluation tách
biệt; các prefix mặc định chứa 2/5/10/20 nhóm. Spy kiểm seed sai không có tác
động phụ; seed hợp lệ được so trực tiếp với membership RNG cũ, lặp lại và đảo/
xáo dòng. Module feature ablation không thay đổi.
