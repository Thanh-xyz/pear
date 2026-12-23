# AP410 — notebook mẫu số AP320

[Notebook](../notebooks/route_label3_denominators_offline.ipynb) là giao diện
offline/synthetic cho [harness AP320](route_label3_denominators_offline.py).
Helper `notebooks/route_label3_denominators_view.py` chỉ định dạng pandas từ
`run_example`; không sao chép classifier hay đổi production metric.

Chạy từ root repo (kernel Python của `.venv`):

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/route_label3_denominators_offline.ipynb
.venv/bin/python -m pytest tests/test_route_label3_denominators_notebook.py tests/test_route_label3_denominators_offline.py -q
git diff --check
```

Notebook lưu bảng coverage overall của cả 7 scenario và breakdown nguồn của
full, ma trận 3×4 cho full/empty/only_unknown/only_label3, và các phân số
numerator/denominator/rate theo cả hai quần thể. Đơn vị counts là dòng, rates là
tỷ phần [0,1]. Mẫu số 0 hiển thị `unknown/null`; không điền 0. Conditional
unsolvable không được định nghĩa vì label3 ngoài quần thể solvable.

Full: valid 13/16, exact/under/over/label3 = 3/4/3/3. Under 4/13 so với 4/10
conditional-solvable. Label3 hợp lệ khác ba unknown pairs bị loại (thiếu label,
tier=3 không hợp lệ, thiếu tier). Nhân chứng `synthetic-2-0` là label0, chọn Pro
sai, local đúng; không suy correctness từ routing label. Seed N/A vì fixture
xác định; notebook in SHA-256 fixture và input modules. Review `not_reviewed`.

Không có biểu đồ (chỉ bảng có trục/đơn vị/mẫu số), không dataset thật, API,
giá tự suy, gold/split hoặc review tay. Giữ grouping nguồn hiện hữu; không sửa
identity literal missing thuộc AP383. Không tick checklist test/review tuần7.
Regression dùng bảng đếm tay độc lập, kiểm null và output notebook đã lưu.
