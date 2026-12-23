# AP304 — Notebook phân rã AUC theo nguồn

[Notebook](../notebooks/source_stratified_auc_offline.ipynb) import trực tiếp
`make_fixture`/`analyze_auc` từ [harness AP299](source_stratified_auc_offline.py).
Không sửa harness, fixture gốc, metric production, label/split/threshold hoặc pins.
Target 1/0 là positive/negative tổng hợp, **không phải AUC đa lớp routing**.

## Chạy lại offline

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/source_stratified_auc_offline.ipynb
.venv/bin/python -m pytest tests/test_source_stratified_auc_notebook.py tests/test_source_stratified_auc_offline.py
git diff --check
```

Run All tạo kernel sạch và lưu bảng/output/1 figure. Fixture cố định không cần
random seed; kiểm đảo dòng dùng seed 304. Bảng provenance chứa SHA-256 của từng
scenario, hash harness canonical theo ID. Đổi ID giữ metric nhưng đổi hash;
đảo dòng giữ cả hash. Không tải dữ liệu, không gọi API/model, không fit.

## Đọc bảng và tương tác

- Bảng summary: pooled, macro, reconstruction, tổng cặp, số nguồn/dòng đủ lớp
  trên tổng nguồn/dòng. Per-source có positives/negatives và reason khi undefined.
- Bảng mọi block positive_source × negative_source: concordant/discordant/ties,
  pairs, credit, AUC, weight, tổng cặp scenario và đóng góp credit/total_pairs.
  Có cả block rỗng; AUC NaN là undefined, không phải 0.
- Hai dropdown HTML lọc scenario/kind trên view có sẵn, không cần ipywidgets hay
  CDN. Frontend phải trust HTML events; frontend chặn thì dùng
  `filter_blocks(scenario, kind, positive_source, negative_source)` và chạy lại ô.
  Không tái chuẩn hóa trọng số theo các dòng nhìn thấy, không tính lại metric.
  Test kiểm hàm lọc, cấu trúc HTML; chưa kiểm click dropdown trong trình duyệt.
- Figure stacked within/between: trục y bắt đầu 0, đơn vị credit/tổng cặp,
  legend và tổng số cặp mỗi scenario. Baseline: 0.09 within + 0.81 between = 0.9.
- Không có mẫu review được chọn; mẫu tự chọn thêm sau phải là `not_reviewed`.

## Kết luận được phép

Baseline 20 dòng/100 cặp, AUC pooled 0.9 nhưng từng nguồn/macro đều 0.5:
score hằng trong nguồn không chứng minh phân biệt trong nguồn. Nguồn positive-only
có AUC undefined nhưng vẫn đóng 10 cặp khác nguồn (tổng 110); macro coverage 2/3,
20/21 dòng. Offset high −1 giữ macro 0.5 nhưng pooled còn 0.1.
Không dùng trung bình block không trọng số để thay pooled; dùng tổng credit /
tổng cặp. Macro cân đều nguồn đủ lớp, không nhất thiết bằng within pair-weighted.

Chỉ hoàn thiện **notebook phân tích nguồn tuần 7**; LOSO thật vẫn mở, không
chứng nhận router thật, không đóng bảng AUC liên-router thực nghiệm tuần 4.
Khác AP274 thay tỷ trọng lỗi và AP290 negative control classifier đóng băng.
Không kiểm leakage/group split hoặc ước lượng bất định; đếm cặp bậc hai chỉ cho
fixture nhỏ. Test chạy notebook thật với socket guard trong kernel, spies gọi
harness, đối chiếu bảng số, 500 tổ hợp filter, figure heights và output đã lưu.
