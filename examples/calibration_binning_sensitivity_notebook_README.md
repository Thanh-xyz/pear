# AP300 — notebook độ nhạy số bin, offline

Mở [notebook](../notebooks/calibration_binning_sensitivity_offline.ipynb), Restart & Run All từ root hoặc `notebooks/`:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/calibration_binning_sensitivity_offline.ipynb
.venv/bin/python -m pytest tests/test_calibration_binning_sensitivity_notebook.py tests/test_calibration_binning_sensitivity_offline.py
git diff --check
```

Notebook gọi `examples.calibration_binning_sensitivity_offline.run_control` (AP294),
không chép estimator, không fit model/calibrator. Fixture literal synthetic,
seed=null, `not_reviewed`; SHA-256 canonical của cả hai vectors (gồm nhãn thiếu)
và fingerprint riêng của vector dự đoán được in trong output.

- Số bin khóa trước: 1, 2, 4, 8; không chọn best-bin theo kết quả.
- Bảng tổng hợp 4 dòng có n_total=6, n_valid=5, n_skipped=1, count_sum=5,
  coverage=n_valid/n_total=5/6; 15 dòng bin giữ bin rỗng/null riêng với zero thật.
- Biên trái đóng/phải mở, bin cuối chứa p=1; điểm đúng biên vào bin bên phải.
  Bin rỗng count=0, mean_pred/frac_pos/abs_gap=null và không vẽ điểm giả.
- Hình 4 panel có đường lý tưởng, trục xác suất 0–1, legend, số bin,
  count từng điểm và mẫu số valid/total. Chỉ vẽ các bin có dữ liệu.
- ECE=[0.1,0.2,0.3,0.3], Brier=0.175 không đổi; harness kiểm input hash
  trước/sau từng lần gọi. Thay ECE không chứng minh model đã thay đổi.

Regression thực thi tất cả code cell trong thư mục tạm, chặn socket/DNS trước
import harness; spy metric để kiểm vector không đổi và so bảng/hình với harness.
Clean-kernel nbconvert là kiểm bổ sung độc lập và lưu output notebook.

**Giới hạn tuần 4:** [week04.md:49](../docs/templates/weeks/week04.md#ngày-5-t6-1812-r7-ngưỡng--chọn-router)
chỉ được hoàn thiện phần minh họa notebook offline. Không đóng ô Platt/isotonic
trên val thật; không có kết quả held-out, thu nhãn/API hay ngưỡng production.
Không suy ECE luôn tăng theo số bin từ một fixture này. Xem thêm
[harness AP294](calibration_binning_sensitivity_README.md).
