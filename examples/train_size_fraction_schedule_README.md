# Hợp đồng lịch fractions — AP527 (offline)

Hỗ trợ phần kiểm hợp đồng lịch chạy của ô tuần 7 **Kích thước dữ liệu train:
train router với 10/25/50/100% train set → AUC/APGR**. Không đóng ô kết quả thật.

`run_train_size_ablation(..., fractions=(x for x in [0.1, 0.25, 0.5, 1.0]))`
chấp nhận iterable không rỗng gồm số hữu hạn trong `(0, 1]`, không nhận bool.
Lịch được tiêu thụ một lần và kiểm hết trước factory/fit/evaluator đầu tiên.
`[]`, `iter(())`, str, bytes, Mapping và giá trị không iterable gây `ValueError`.
Tỷ lệ cuối không hợp lệ cũng chặn mọi callback; không chạy một phần lịch.

Ca lịch rỗng từng có thể tạo kết quả rỗng không hữu ích trong luồng ablation;
snapshot đầu AP527 đã có chặn rỗng nhưng chưa hoàn chỉnh hợp đồng kiểu lịch.
Regression nay khóa cả lịch rỗng và kiểu không hợp lệ. Không sắp xếp hoặc loại
trùng lịch; `[1.0, 0.25, 0.25, 0.1]` vẫn chạy đủ bốn lượt theo đúng thứ tự.
Không đổi seed, sampling nhóm, cách làm tròn hay lịch mặc định.

Chạy kiểm synthetic, không API và không dữ liệu val/test thật:

```bash
.venv/bin/python -m pytest tests/test_train_size_fraction_schedule.py tests/test_ablation.py tests/test_train_size_seed_preflight.py tests/test_train_size_row_order_invariance.py -q
```

Các metric trong test là sentinel synthetic, không phải AUC/APGR đo thực tế.
Test pass chỉ xác minh hợp đồng phần mềm, không nghiệm thu ablation thật,
chất lượng router hay toàn bộ dữ liệu. Kết quả AUC/APGR thật vẫn chưa xác minh.
