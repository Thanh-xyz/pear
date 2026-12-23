# AP523 — cùng evaluation ID qua nhiều seed (offline)

Chạy từ repo root:

```bash
.venv/bin/python -m examples.router_seed_repeated_units_offline
.venv/bin/python -m pytest tests/test_router_seed_repeated_units_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/router_seed_repeated_units_offline.ipynb
```

Notebook: [router_seed_repeated_units_offline.ipynb](../notebooks/router_seed_repeated_units_offline.ipynb).
Logic dùng chung: [example](router_seed_repeated_units_offline.py), import
`classify_route_error` và `summarize_route_errors` từ `eval/error_analysis.py`;
không đổi evaluator, audit, gold hay split. Không API, không tải dữ liệu, không fit.
Fixture khai báo trước 3 seed (11,23,37), 6 ID, 3 nhóm, 18 dự đoán;
nhãn routing, dự đoán và correctness đáp án đều synthetic cố định, không phải benchmark.
Correctness đáp án là quan sát riêng, không suy từ nhãn routing dù fixture này có số lỗi bằng nhau.

## Hai estimand, không phải hai cách gọi cùng metric

- Mean routing error: trung bình đều qua 3 seed, mỗi seed có mẫu số 6 câu.
  Lỗi mỗi seed: 2/6, 1/6, 2/6 → 5/18 = 27,78%.
- Câu từng under-route: union ID có under-route ở ít nhất một seed,
  4/6 = 66,67%. Mẫu số là 6 câu duy nhất, không phải 18 lần dự đoán.
  Mean under-route là (1/6 + 1/6 + 2/6)/3 = 22,22%.
- Từng routing error bất kỳ: 5/6, phân biệt với từng under-route 4/6.
  Số nhóm là thông tin cấu trúc, không tự động là cỡ mẫu độc lập.

Nhân bản run với cùng seed làm trùng `(seed,id)` và bị từ chối, không dedup ngầm.
Thêm seed mới dự đoán giống hệt giữ 6 câu/3 nhóm, tăng số dòng và seed;
mean có thể đổi vì trọng số các kết quả seed thay đổi, union ever giữ nguyên.
Hoán vị dòng không đổi bảng hoặc hash chuẩn hóa. Hash định danh nội dung,
không chứng nhận chất lượng. Mẫu rà mặc định `not_reviewed`.

Phạm vi đầu vào cố ý hẹp: panel đầy đủ cùng ID/group/label qua seed, nhãn 0–2,
correctness boolean quan sát đủ; empty, thiếu outcome, label3, panel lệch, metadata
mâu thuẫn đều bị từ chối. Phân tích từng cấu hình ablation bằng một panel riêng;
nếu gộp nhiều config phải bổ sung config vào khóa trước, không gọi chúng là seed mới.
Không công bố CI hoặc kiểm định giả định 18 dòng seed×ID độc lập; cũng không
coi 6 câu cùng 3 nhóm là chắc chắn độc lập. Ever-rate phụ thuộc số seed quan sát.

Liên hệ [tuần 7](../docs/templates/weeks/week07.md): hỗ trợ ô ma trận lỗi,
under/over-route và ablation train-size/feature bằng việc làm rõ đơn vị và mẫu số.
Không thay ma trận test thật, rà tay 30 under-route/20 over-route, hay kết quả
ablation thật. Notebook chỉ hiển thị bảng nhỏ, không biểu đồ, không CI, không dataset thật.
