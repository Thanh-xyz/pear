# AP285 — notebook AP210, synthetic/offline

Mở `notebooks/ablation_group_weighting_offline.ipynb`, chọn kernel repo rồi Run All.
Notebook import AP210, không thay evaluator, gold, split hoặc dữ liệu thật.
Hai estimand (uniform row và uniform group-then-row) dùng cùng predictions;
không chọn mẫu số theo thứ hạng. Bản sao thay trọng số, không thêm thông tin độc lập.
Group macro bất biến chỉ trong fixture có correctness small-a đồng nhất.

Kiểm từ root:
```
.venv/bin/python -m pytest tests/test_ablation_group_weighting_notebook.py tests/test_ablation_group_weighting_offline.py
git diff --check
```

Tests Run All kernel sạch, kiểm output HTML/PNG, parity helper, fixture hash khóa,
offline guard, số fit/predict và bất biến prediction/fit khi nhân bản không refit.
Không ghi artifact từ notebook/test; report kiểm lưu riêng ở
`data/processed/autopilot/20261222-sol2/artifacts/AP285/`.
Chỉ đóng giao diện kiểm tổng hợp week07:25–26, không hoàn tất ablation thật.
