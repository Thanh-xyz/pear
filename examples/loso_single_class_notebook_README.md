# AP427 — notebook LOSO một lớp (synthetic/offline)

Mở `notebooks/loso_single_class_offline.ipynb` và Run All từ kernel sạch.
Notebook gọi `examples.loso_single_class_offline.run_example(seed=419)` đã được
AP419-R1 review PASS; không chép logic fit hay AUC. Không ghi artifact khi chạy cell.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/loso_single_class_offline.ipynb --output loso_single_class_offline.ipynb --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP427
.venv/bin/python -m pytest tests/test_loso_single_class_offline.py tests/test_loso_single_class_notebook.py
```

4 nguồn/28 dòng, mỗi dòng một nhóm. Bảng từng nguồn có số nhóm, mẫu, lớp,
AUC nullable + lý do, Brier và log loss trung bình mỗi dòng. Hai fold/10 dòng
một lớp không có AUC; 2 fold/18 dòng còn lại hợp lệ. Mẫu số fold 4 và dòng 28
được trình bày riêng. Macro chỉ trên 2 fold hợp lệ; pooled OOF không thay macro.
JSON output giữ `null`; bảng pandas hiển thị undefined có chú giải, không điền số.
Không có biểu đồ hoặc mẫu tự chọn; mẫu tương lai phải mặc định `not_reviewed`.

Test chạy notebook thật trong kernel mới, spy public harness, chặn mạng và
kiểm mẫu số/lớp/metric; đọc saved JSON outputs đối chiếu harness, không chỉ
kiểm file tồn tại. Exception fit không bị nuốt. Phần chẩn đoán thiếu dữ liệu,
lỗi fit và chất lượng kém là ranh giới diễn giải, không phải đối chứng mới.
Không chứng minh tổng quát hóa thật, không đóng APGR hoặc nghiệm thu LOSO thật.
