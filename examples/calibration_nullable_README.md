# Calibration với nhãn pandas nullable (AP156)

## Lỗi trước và sau

Trước sửa, `fit_tier_calibrator([.2, .8],
pd.Series([pd.NA, 1], dtype='Int64'))` phát sinh
`TypeError: boolean value of NA is ambiguous`: phép so sánh sentinel chuỗi
được thực hiện trước khi kiểm missing. Nhãn nullable `boolean` cũng bị ảnh hưởng.

Sau sửa, chỉ so sánh `skipped_cascade` khi giá trị là chuỗi; `pd.NA`, `None`
và `numpy.nan` đi qua nhánh missing hiện có và bị loại khỏi dữ liệu fit,
không bị đổi thành nhãn 0. Nhánh lấy nhãn từ mapping của `CalibratedRouter`
cũng bảo vệ phép so sánh sentinel. Không thay thuật toán Platt/isotonic.

## Kiểm chứng offline

Chạy từ thư mục repo:

```bash
.venv/bin/python -m pytest tests/test_calibration_nullable_labels.py tests/test_threshold_router.py tests/test_calibration_thresholds_notebook.py -q
```

Regression kiểm cả hai phương pháp, Series `Int64`/`boolean`, hỗn hợp missing,
metadata đếm tay, đối chiếu fit đã lọc missing, all-missing giữ raw scores,
single-class giữ constant fallback và nhãn container/ngoài miền bị từ chối
bằng `ValueError`. Có kiểm mapping chứa trực tiếp scalar `pd.NA`.

Toàn bộ phạm vi là fixture tổng hợp và notebook offline; không API, không cài
dependency, không thay threshold/config/gold/split hoặc file pin thu nhãn.
Ô week04:49 chỉ hoàn thiện phần code xử lý nhãn thiếu và regression nullable;
**chưa nghiệm thu calibration trên val thật** hay reliability diagram dữ liệu thật.
Coordinator vẫn cần review độc lập trước khi nhận code và cập nhật templates.
