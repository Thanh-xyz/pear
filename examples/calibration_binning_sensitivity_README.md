# AP294 — độ nhạy reliability theo số bin (offline)

Chạy từ root, không cần key/network/dataset:

```bash
.venv/bin/python -m examples.calibration_binning_sensitivity_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP294
.venv/bin/python -m pytest tests/test_calibration_binning_sensitivity_offline.py
```

Harness gọi **compute_reliability_bins hiện hành**, không viết lại metric. Vectors
literal khóa trước: p = [0, 1/4, 1/2, 3/4, 1, 3/8], y = [0, 1, 0, 1, 1, null].
Không RNG (seed null), không fit/router/calibrator, không đổi threshold hay cấu hình
triển khai. Các n_bins = 1, 2, 4, 8 được định trước, **không chọn số bin theo kết quả
held-out**. Không đọc nhãn thật, không lặp kiểm source coverage hay fit isolation.

## Phản ví dụ tính tay

Cặp cuối bị bỏ vì thiếu nhãn: n_total=6, n_valid=5, n_skipped=1.
Với 1 bin: mean(p)=1/2, mean(y)=3/5, nên ECE=MCE=1/10.
Với 2 bin: bin [0,1/2) có count=2, gap=|1/2-1/8|=3/8;
bin [1/2,1] có count=3, gap=|2/3-3/4|=1/12.
ECE=(2/5)(3/8)+(3/5)(1/12)=1/5, MCE=3/8.
Với 4 bin, gap lần lượt 0, 3/4, 1/2, 1/8 và count 1,1,1,2:
ECE=3/10, MCE=3/4. Với 8 bin cũng ECE=3/10, MCE=3/4,
nhưng xuất hiện bin rỗng. Không suy ra metric luôn tăng cho mọi cách chia bin.
Brier luôn bằng (0+9/16+1/4+1/16+0)/5 = **7/40 = 0.175**.
Dự đoán/vector và SHA-256 không đổi; chỉ cách tổng hợp theo bin thay đổi.

Quy ước production: biên trái đóng, biên phải mở, riêng bin cuối chứa p=1;
giá trị đúng biên nội bộ thuộc bin bên phải. Bin rỗng có count=0 và
mean_pred/frac_pos/abs_gap=null (không gán 0 giả). Tổng count=n_valid.

## Đầu ra và giới hạn

- `manifest.json`: vectors đầy đủ, nguồn synthetic, bin counts khóa trước,
  chính sách và canonical input SHA-256 (gồm nhãn missing).
- `results.json`: production metrics đầy đủ, null giữ nguyên.
- `summary.csv`: n_bins, counts, ECE/MCE/Brier, hash.
- `bins.csv`: mọi bin (kể cả rỗng), biên/count/mean/gap cùng ECE/MCE/Brier.

Test chặn socket/DNS trước khi import harness, kiểm gọi metric thật, không mutate,
hash cố định, tái lập byte đầu ra và biên bin/missing. Đây là **kiểm cách trình bày**,
không phải bằng chứng hiệu chỉnh R4 thật, không phải bảng tổng hợp val, không đóng
toàn bộ ô calibration tuần 4. Calibration Platt/isotonic trên val và reliability
diagram thật vẫn cần bằng chứng riêng sau cổng dữ liệu được duyệt.
