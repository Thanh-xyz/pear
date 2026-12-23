# Learning curve: plateau ngân sách do ceil (AP536, offline)

Chạy từ repo root:

```bash
.venv/bin/python -m examples.train_size_rounding_plateaus_offline
.venv/bin/python -m pytest tests/test_train_size_rounding_plateaus_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/train_size_rounding_plateaus_offline.ipynb --output train_size_rounding_plateaus_offline.ipynb --ExecutePreprocessor.timeout=180
```

Notebook: [train_size_rounding_plateaus_offline.ipynb](../notebooks/train_size_rounding_plateaus_offline.ipynb).
Logic CLI và notebook dùng chung `run_example`, gọi **run_train_size_ablation thật**.
Spy chỉ ghi fit input; evaluator xác định trả synthetic accuracy, không fit model thật,
không inference/live, không AUC/APGR hay kết luận số nhãn cần cho dữ liệu thực.

## Tỷ lệ danh nghĩa không phải ngân sách độc lập

Với G nhóm, helper chọn `ceil(fraction * G)` nhóm trong cùng một hoán vị seed=42.
Ở G=3, lịch 10/20/25/50/100% tạo ngân sách nhóm **1/1/1/2/3**:
ba tỷ lệ đầu có cùng nhóm, cùng dòng và cùng tập fit. API vẫn fit **5 lần**,
không bỏ các dòng trùng và không thay semantics. `same_members_as_index` tham chiếu
chỉ số đầu tiên (0-based, trong từng case); `repeated_membership` đánh dấu trùng tập.
Không xem ba mốc đầu là ba bằng chứng độc lập hoặc ba mức thu nhãn khác nhau.

Đối chứng G=20 tạo **2/4/5/10/20** nhóm khác nhau. Case nhóm lệch kích thước
1/4/9 cho thấy phần trăm nhóm không phải phần trăm dòng; bảng ghi cả hai tỷ lệ thực.
Giữ nguyên 4 dòng evaluation group/ID/question-disjoint và hash eval ở mọi fit,
thậm chí giữa ba case; tập train là prefix lồng nhau theo nhóm.

Bảng ghi fraction yêu cầu, n_train_groups, n_train_rows và SHA256 của tập nhóm
**thực fit**, được so khớp với manifest tái dựng riêng từ fixture và seed.
Hash row membership ràng buộc cả ID lẫn nhóm; không chỉ so số lượng.
Hash là fingerprint provenance, không phải thước đo chất lượng mô hình.

## Phân biệt hai loại plateau

* **Plateau do làm tròn**: cùng thành viên train dù fraction khác nhau; kết luận
  bằng identity/hash, không dựa trên metric bằng nhau.
* **Plateau metric/model**: tập train có thể khác nhau nhưng điểm không tăng.
  Trong demo điểm luôn 1 do evaluator cố định, kể cả đối chứng G=20; đây không
  phải bằng chứng model học xong. Trong benchmark thật còn cần kiểm seed/router,
  eval cố định và bất định trước khi diễn giải learning curve.

Không sửa API ablation, gold/split, threshold hoặc tracking chung. Ngân sách live,
usage và chi phí không đo (`unknown`); không suy từ kiểm offline sang chất lượng thật.
