# AP328 — negative control hình học L2 (offline)

Chạy từ repo root:

```bash
.venv/bin/python examples/feature_regularization_control_offline.py --output data/processed/autopilot/20261222-sol2/artifacts/AP328
.venv/bin/python -m pytest tests/test_feature_regularization_control_offline.py
```

## Khóa trước khi so

Fixture `ap328-synthetic-v1`, NumPy `default_rng(328)`: 120 train, 80 evaluation,
3 tọa độ Gaussian, nhãn nhị phân synthetic từ latent tuyến tính cộng nhiễu.
ID, group (hai dòng/nhóm), nội dung khác nhau giữa hai split; không dùng dataset,
gold, split hay nhãn routing thật. Không dùng encoder, API hoặc download.
Không scale hay normalize sau nhân bản. Không thêm feature thủ công/nguồn.
Ba lần fit LogisticRegression L2 thực sự, `lbfgs`, không intercept, seed 328,
`tol=1e-12`, `max_iter=10000`: baseline C=0.01; bốn bản sao toàn bộ embedding
với C=0.01; bốn bản sao với C=0.0025. Không grid search, không chọn C/seed/
fixture theo evaluation. Nhãn evaluation không được đọc, kể cả lúc xuất fixture;
test xóa/đảo/thay nhãn phải giữ nguyên fit và dự đoán. Không đòi accuracy thay đổi.

## Vì sao phải hiệu chỉnh C

Với `z=[x,...,x]` gồm k block và hệ số block `w_j`, hệ số hiệu dụng
`beta=sum_j w_j`. Tại beta cố định, min `sum_j ||w_j||² = ||beta||²/k`,
đạt khi mọi `w_j=beta/k`. LogisticRegression L2 tương đương tối ưu
`sum(loss) + ||w||²/(2C)` (không sample/class weight).
Giữ C làm penalty hiệu dụng giảm k lần dù không thêm thông tin nào;
chọn `C_duplicate=C_baseline/k` khôi phục objective trên beta.
Không so raw coefficient norm trực tiếp: norm đó tự giảm sqrt(k) khi chia
trọng số đều. So xác suất và norm/vector beta sau cộng các block.
Không suy rộng công thức cho chỉ nhân bản một phần feature hoặc penalty khác.

## Tiêu chí và telemetry

Khóa absolute tolerance xác suất `2e-6`, vector/norm beta `2e-5` trước chạy;
solver stopping criterion không phải cam kết sai số tham số nên dùng dung sai
thực dụng rộng hơn `tol`, đồng thời kiểm cả vector và norm. Fixed-C phải có
max probability delta > `1e-3` và effective norm delta > `2e-5` trên fixture
này, không phải định lý mọi fixture. Không ép đổi nhãn dự đoán hoặc accuracy.
Mọi fit phải không có ConvergenceWarning và n_iter < max_iter; không hội tụ
hay không đạt tiêu chí sẽ exit 1, không tự nới tolerance hoặc thử seed khác.
`result.json` lưu fixture, SHA256 canonical JSON, exact fit inputs/hash,
tham số, n_iter/cảnh báo, raw/effective coef, xác suất, versions và checks.
`metrics.csv` ghi số chiều, C, norm, delta và hội tụ.

## Phạm vi kết luận

Khác AP324 (lệch thứ tự tọa độ): ở đây train/evaluation dùng **cùng** phép
nhân bản đúng thứ tự, không lỗi coordinate alignment. Khác AP298 (thiên lệch
chọn biến thể thắng): đây là ba cấu hình khóa trước, không chọn theo held-out.
Kết quả chỉ chứng minh confound regularization trên negative control synthetic
có fit thực, không chứng minh feature thủ công/nguồn có ích hoặc vô ích.
Không sửa `eval/feature_ablation.py`: clone cùng classifier/C là đối chứng vận
hành hữu ích nhưng chưa tách riêng tác động thông tin và hình học penalty.
Ô week07 về **kết quả ablation thật vẫn mở**; không tune trên held-out.
