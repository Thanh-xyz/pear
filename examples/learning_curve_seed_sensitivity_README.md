# AP227 — Learning curve: subset-membership seed sensitivity (offline)

Chạy từ repo root, không cần key hoặc dữ liệu thật:

```bash
.venv/bin/python -m examples.learning_curve_seed_sensitivity_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP227/demo
.venv/bin/python -m pytest tests/test_learning_curve_seed_sensitivity_offline.py tests/test_train_size_learned_example.py tests/test_train_size_manifest_example.py
```

Fixture synthetic cố định seed 42: train 160 dòng/20 nhóm; evaluation 48 dòng/6
nhóm. Mỗi nhóm train có đủ hai lớp cho cả ba correctness head. Không đọc hoặc
sửa train/val/test thật, nhãn routing, threshold, hoặc gọi API. Socket network
bị chặn khi chạy. Import không fit, không ghi file.

## Biến thay đổi và biến khóa

- Chỉ seed **thành viên tập con nhóm** thay đổi: `(11, 23, 37, 53, 71)`, khóa
  trước khi xem metric; không chọn seed tốt nhất.
- Gọi API hiện có `run_train_size_ablation` một lần/seed, các fraction
  10/25/50/100%. Tái dùng nested prefixes của hoán vị nhóm, làm tròn lên;
  tương ứng 2/5/10/20 nhóm và 16/40/80/160 dòng. Không viết sampler mới.
- Fixture, thứ tự dòng train, evaluation ID/nội dung/nhãn và evaluator mặc định
  giữ nguyên. Trong mỗi seed, các tập nhóm lồng nhau. Train/eval disjoint theo
  ID, nhóm và nội dung chuẩn hóa. 100% dùng cùng thứ tự toàn bộ dòng train nên
  fit inputs và predictions giống nhau qua mọi seed.
- Tái dùng `LearnedRouter`: ba head `StandardScaler + LogisticRegression`
  độc lập, `C=1`, `solver=lbfgs`, `max_iter=1000`, **random_state=42** ở mọi fit.
  Scaler chỉ fit trên tập con train. Ghi actual estimator parameters cho mỗi
  head; không thay classifier seed cùng sampling seed.
- Dùng evaluator hiện có (grid cố định 0..1 bước .05), không tạo công thức
  APGR mới. Correctness target synthetic không phải nhãn routing.

## Bằng chứng và cách đọc

`sensitivity.json` chứa toàn fixture/hash, thành viên ID/group thực sự nhận bởi
`fit`, hash toàn frame, mảng feature/target đã dùng, cấu hình và hệ số head,
hash evaluation, probabilities ghép rõ theo evaluation ID, metric từng
seed/fraction. Hash là SHA256 UTF-8 sorted-key compact strict JSON, bảo toàn
thứ tự dòng. `metrics.csv` và `summary.csv` phục vụ xem bảng.

Summary là **descriptive subset-seed sensitivity**: median/min/max trên các
seed cho từng metric/fraction, có số seed được định nghĩa; không phải CI tổng
thể, bootstrap, hay các dataset độc lập. Metric không xác định giữ `null` /
`unknown` và không đưa vào thống kê; billed cost/token usage là `null`.
Chi phí trong evaluator chỉ là đơn vị synthetic minh họa, không phải giá API.
Không suy ra cần bao nhiêu nhãn thật, kể cả khi đường cong toy bão hòa hoặc
metric không biến thiên. Predictions có thể biến thiên ngay cả khi AUC trùng.

Khác **AP216**: AP216 thay seed huấn luyện RandomForest cho feature ablation
trên membership cố định; AP227 khóa classifier và thay membership.
Khác **AP205**: AP205 thay nhiễu nhãn train; AP227 giữ nguyên tất cả nhãn.
Ba thí nghiệm không thay thế kết luận learning curve held-out trên dữ liệu thật.

Tests chặn network, kiểm actual fit inputs/head config, nested membership,
evaluation lock/disjointness, full-data invariance, khác membership ở mức nhỏ,
summary, JSON hữu hạn/unknown, và hai phép biến hình: đảo nhãn eval không đổi
fit/predictions; đảo thứ tự seed cho report và artifact chuẩn hóa giống hệt.
