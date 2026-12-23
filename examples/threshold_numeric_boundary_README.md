# R7 numeric boundary — offline validation only

Liên kết checklist: [week04 — Ngày 5: R7 Ngưỡng & chọn router](../docs/templates/weeks/week04.md#ngày-5-t6-1812-r7-ngưỡng--chọn-router),
ô chọn τ theo ngân sách / accuracy (dòng 48), và bảng tổng hợp trên val (dòng 50).

Đây chỉ là nghiệm thu validation offline bằng dữ liệu tổng hợp, không fit,
không chọn hay thay đổi ngưỡng sử dụng thực tế, gold, split, config hoặc gọi API.
Không thay thế bảng tổng hợp trên val và không đánh dấu hoàn tất checklist R7.

```bash
.venv/bin/python -m pytest tests/test_threshold_router.py tests/test_threshold_numeric_boundary.py
git diff --check
```

- Constraint `10**10000` ở budget/target nhận `ValueError`.
- Threshold, accuracy hoặc cost không biểu diễn được thành float hữu hạn làm
  dòng metric không đủ điều kiện; không biến thành lỗi model hay nhãn routing.
- Count nguyên Python vẫn được kiểm tra chính xác, kể cả hai count lớn chênh 1.
  Cost total/count dùng tỉ số nguyên chính xác, chỉ làm tròn kết quả cuối sang float;
  ví dụ `1e308 / 10**309` vẫn xấp xỉ `0.1` USD/query.
- Tỉ số nhỏ hơn miền biểu diễn float có thể underflow về `0.0`; đây là giới hạn
  biểu diễn số, không phải xác minh giá miễn phí hoặc chi phí thực tế bằng 0.
- Cost column mâu thuẫn và chuyển USD/query sang USD/1000 bị overflow vẫn nhận
  `ValueError`; cost không hữu hạn không được công bố là feasible.
- Tie-break và hệ số quy đổi 1000 giữ nguyên.
