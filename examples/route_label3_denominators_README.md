# AP320 — mẫu số routing offline/synthetic

Ví dụ này chỉ kiểm tích hợp hai evaluator hiện hành, không tạo classifier mới,
không đổi metric production, không đọc gold/held-out, không gọi API và không tự
ghi artifact. Chạy tại root repo:

```bash
.venv/bin/python -m examples.route_label3_denominators_offline
.venv/bin/python -m pytest tests/test_route_label3_denominators_offline.py tests/test_error_analysis.py -q
```

Liên hệ [week07, dòng 13–17](../docs/templates/weeks/week07.md): ma trận tầng dự
đoán × nhãn thật, under-route và over-route theo nguồn. Đây **không phải ma trận
test thật**; chỉ hoàn tất tiêu chí con kiểm chứng mẫu số. Không tick checklist
thực nghiệm từ fixture này; không thay phân tích thiệt hại correctness AP072,
review AP176/AP191 hoặc selection bias AP311.

## Bảng đếm tay (16 dòng synthetic)

Mỗi cặp trong ma trận xuất hiện một lần, cộng thêm cặp (0,2). Ba dòng bị loại:
thiếu label, predicted tier=3 với label=3, và thiếu predicted tier. Dòng thứ hai
chứng minh có label3 nhưng predicted tier không hợp lệ vẫn là unknown pair.

| predicted tier / true label | 0 | 1 | 2 | 3 |
|---|---:|---:|---:|---:|
| 0 | 1 | 1 | 2 | 1 |
| 1 | 1 | 1 | 1 | 1 |
| 2 | 1 | 1 | 1 | 1 |

Tổng ô = n_valid = 13; n_total = 16 = 13 + 3 excluded. Các bucket:

| nguồn | total | valid | exact | under | over | label3 | unknown excluded |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 6 | 5 | 1 | 3 | 0 | 1 | 1 |
| B | 5 | 4 | 1 | 1 | 1 | 1 | 1 |
| thiếu nguồn (`<missing>`) | 4 | 4 | 1 | 0 | 2 | 1 | 0 |
| chuỗi nguồn `unknown` | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| **tổng** | **16** | **13** | **3** | **4** | **3** | **3** | **3** |

## Hai loại mẫu số, không ghi đè metric

`production_summary` giữ nguyên output `summarize_route_errors`. Trong scope full,
under_route_rate = **4/13**, over_route_rate = **3/13**, exact_rate = 3/13,
unsolvable_label3_rate = 3/13; exclusion = **3/16**, coverage = **13/16**.
Label3 hợp lệ nằm trong mẫu số valid, không phải under-route hay nhãn thiếu.

`example_denominators` là view minh họa riêng với `numerator`, `denominator`,
`rate`, theo tổng và từng nguồn. `all_valid_pairs` dùng mọi valid pair;
`conditional_solvable_pairs` chỉ dùng valid pair nhãn 0/1/2: under = **4/10**,
over = **3/10**, exact = **3/10**. Không có conditional label3 rate vì label3
không nằm trong nhóm solvable.

Các scope trong JSON cho đối chứng:

| scope | valid/total | under/valid | over/valid | under/solvable | over/solvable |
|---|---:|---:|---:|---:|---:|
| solvable | 10/10 | 4/10 | 3/10 | 4/10 | 3/10 |
| solvable_plus_unknown | 10/13 | 4/10 | 3/10 | 4/10 | 3/10 |
| solvable_plus_label3 | 13/13 | 4/13 | 3/13 | 4/10 | 3/10 |

Thêm unknown chỉ đổi coverage/exclusion và total, không đổi counts/rates của
valid pair. Thêm label3 tăng mẫu số valid nhưng giữ tử số under/over. Empty,
only-unknown và only-label3 giữ axes 3×4; mẫu số bằng 0 cho rate **null**, không
phải 0. Only-label3 có under/valid = over/valid = 0/3, nhưng conditional rates
là null. Hoán vị không đổi kết quả sau khi đối chiếu bằng tên nguồn.

## Nhãn routing không phải correctness tại tầng chọn

Fixture `synthetic-2-0` có vector `(True, False, False)` cho local/flash/pro,
label=0, predicted=2. Đây là over-route **nhưng tầng chọn sai**. Không suy mọi
over-route vẫn đúng, hoặc mọi under-route chắc chắn mất chất lượng. Các cột
correctness synthetic chỉ minh họa giới hạn của nhãn; evaluator routing không
thay chúng bằng correctness suy từ label. Không đo thiệt hại nhân quả, chất lượng
thật hoặc mất tiền thực tế; giá chưa cung cấp nên tổng chi phí là null.

Bằng chứng test nằm ở [test tích hợp](../tests/test_route_label3_denominators_offline.py);
logic production ở [error_analysis](../eval/error_analysis.py) không bị sửa.
