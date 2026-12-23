# AP210 — cùng prediction, khác estimand (synthetic/offline)

Liên hệ [week07](../docs/templates/weeks/week07.md), dòng 24–25: train-size
ablation và feature ablation. Ví dụ này chỉ đóng phần **kiểm ý nghĩa metric
offline**, không hoàn tất thực nghiệm thật hay trả lời cần bao nhiêu nhãn.
Không chèn các số synthetic này vào kết quả held-out tuần 7/8.

Chạy từ repo root, không key/API/dataset thật:

```bash
.venv/bin/python -m examples.ablation_group_weighting_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP210
.venv/bin/python -m pytest tests/test_ablation_group_weighting_offline.py -q
```

## Thiết kế khóa trước

12 dòng train / 6 nhóm; 12 dòng eval / 3 nhóm kích thước 8, 2, 2. Train/eval
không chung ID, nhóm hay nội dung chuẩn hóa NFKC/casefold/whitespace. Hai stump
`DecisionTreeClassifier(max_depth=1, random_state=210)` được fit thật riêng trên
feature x hoặc z của train, không dùng ID/nhóm/target làm feature. Train có x=z,
eval có x=-z; target synthetic được định nghĩa sẵn để nhóm lớn hợp x và hai nhóm
nhỏ hợp z. Đây là **thiết kế minh họa có chủ ý**, không phát hiện thực nghiệm về
router. Không tìm seed, tối ưu eval, đổi threshold/split hay bảng score giả fit.
Không đổi helper ablation, nhãn routing hoặc dữ liệu thật đang có.

## Hai câu hỏi khác nhau trên cùng một bảng prediction

- **Row-weighted accuracy** = tổng số đúng / N: lấy đều một dòng quan sát,
  nhóm lớn có trọng số n_g/N.
- **Equal-group accuracy** = (1/G) Σ_g (số đúng trong nhóm g / n_g): lấy đều
  một nhóm rồi lấy đều một dòng trong nhóm. Không phải macro theo class.

| Variant | Row-weighted | Equal-group |
|---|---:|---:|
| x_only | 2/3 | 1/3 |
| z_only | 1/3 | 2/3 |
| Delta ghép cặp z_only − x_only | −1/3 | +1/3 |

Một bảng wide lưu ID, group, target và cả hai prediction. Delta được tính từ
chênh lệch correctness trên **từng ID chung**, rồi tổng hợp bằng cả hai trọng
số. Không chọn estimand cho thuận lợi; phải khai báo câu hỏi dân số mục tiêu
trước phân tích. Các metric này là accuracy, **không phải AUC/APGR**.

## Perturbation không refit

Sao một quan sát nhóm small-a tám lần với ID mới, giữ nguyên nhóm, prediction
và target; N đổi 12 → 20, G vẫn 3, kích thước nhóm thành 8, 10, 2. Row accuracy
của x/z thành .4/.6; delta thành +.2. Group accuracy vẫn 1/3 và 2/3, delta +1/3.
Không fit/predict lại; copy chỉ là thay trọng số báo cáo, không thêm thông tin độc lập.
**Bất biến group macro chỉ đúng ở fixture khóa này** vì mọi dòng small-a có
cùng correctness theo mỗi variant. Sao tùy ý một dòng trong nhóm không đồng
nhất nói chung có thể đổi cả group macro; sao đều toàn nhóm mới giữ group mean.

## Không đồng nhất với leakage hay bootstrap nhóm

AP135/AP154 kiểm split không rò nhóm; AP182 kiểm resampling/uncertainty ghép
nhóm; AP205 kiểm nhiễu nhãn train. Cả split sạch và whole-group bootstrap đều
không tự quyết định estimand. Bootstrap phải tái tính đúng statistic đã chọn;
resample nhóm rồi gộp tất cả dòng vẫn có thể cho row-weighted statistic, không
tự thành equal-group accuracy. Ví dụ này không ước lượng CI hay claim ý nghĩa
thống kê, chỉ minh họa khác biệt point estimand trên predictions cố định.

Artifact có fixture CSV, prediction gốc/copy, metrics, per-group accuracy,
paired delta CSV và report JSON kèm hash fixture, train IDs và tree fit metadata.
Usage/cost là null (unknown/not applicable), không phải giá provider bằng 0.
