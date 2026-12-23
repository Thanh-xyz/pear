# AP299 — AUC theo nguồn, offline

Phạm vi: harness diễn giải AUC tuần 4/7 trên fixture **tổng hợp khóa trước**.
Không fit classifier, không hoán vị feature, không gọi API, không đổi nhãn routing.
Không thay bảng metric hiện hành và không phải kết quả held-out/LOSO thực nghiệm.

## Chạy lại

```bash
.venv/bin/python examples/source_stratified_auc_offline.py
.venv/bin/python -m pytest tests/test_source_stratified_auc_offline.py
```

CLI xuất JSON xác định, có SHA-256 nội dung fixture sắp theo ID. Không cần seed cho
fixture cố định. Test đảo dòng dùng seed 299, chặn socket cả khi import và thực thi.
Hàm `analyze_auc` nhận DataFrame gồm ID duy nhất, source chuỗi không rỗng,
target số nhị phân 0/1, score số hữu hạn. Score lớn hơn nghĩa là ưu tiên positive;
score là ranking score, không bắt buộc xác suất. Thiếu/sai dữ liệu bị từ chối,
không âm thầm bỏ dòng. API không sửa input. Không kiểm group leakage ở harness này.

## Định nghĩa và bằng chứng tính tay

AUC = (cặp concordant + 0.5 × cặp tie) / (N_positive × N_negative).
Tie là hai score bằng nhau chính xác, không dùng epsilon. Cặp có hướng:
source của positive trước, source của negative sau. Xuất mọi block nguồn,
kể cả block không có cặp; gộp thành nội nguồn (`within`) và liên nguồn (`between`).
Trọng số mỗi block bằng số cặp / tổng cặp; tổng `weight × auc` trên block có cặp
khôi phục pooled AUC. Block rỗng có AUC null; không nhân null với trọng số 0.
Nếu không có cặp toàn cục, pooled AUC, reconstruction và trọng số đều null.

Fixture có 20 dòng: high có 9 positive, 1 negative, tất cả score 0.9;
low có 1 positive, 9 negative, tất cả score 0.1. Mỗi nguồn đều đủ hai lớp,
nhưng ranking trong từng nguồn hoàn toàn vô ích (tie toàn bộ).

| Phần | Concordant | Discordant | Tie | Cặp | Trọng số | AUC |
|---|---:|---:|---:|---:|---:|---:|
| Nội nguồn | 0 | 0 | 18 | 18 | 0.18 | 0.5 |
| Liên nguồn | 81 | 1 | 0 | 82 | 0.82 | 81/82 |
| Pooled | 81 | 1 | 18 | 100 | 1 | 0.9 |

Macro theo nguồn = trung bình **đều** AUC của các nguồn đủ hai lớp = 0.5.
Không phải trung bình theo số dòng hoặc số cặp; nhìn chung macro không bằng
AUC nội nguồn gộp, vì gộp nội nguồn cân theo N_positive,s × N_negative,s.
Đối chiếu dùng `sklearn.metrics.roc_auc_score`, cùng evaluator với
`examples/loso_learned_offline.py`; `src/metrics.py` hiện không có ROC AUC nhị phân
phù hợp (APGR là diện tích đường routing khác nghĩa). Không sửa module metric.

Nguồn chỉ một lớp có AUC null kèm lý do, không tự đổi thành 0. Báo số nguồn
đủ hai lớp/tổng nguồn, coverage và số dòng thuộc nguồn đủ lớp. Những nguồn
không đủ lớp vẫn đóng góp cặp liên nguồn nếu có lớp đối ứng ở nguồn khác.
Test thêm nguồn positive-only cho coverage 2/3 và tổng 110 cặp.

Dịch score high đi -1 không đổi thứ hạng nội nguồn, macro vẫn 0.5 nhưng pooled
giảm 0.9 xuống 0.1. Đây là phản ví dụ minh họa tác động offset/source prevalence,
không phải bằng chứng model thật đã học thuộc nguồn. Một test độc lập gồm bốn
cặp với 1 thắng, 2 thua, 1 tie xác nhận AUC = 1.5/4 = 0.375.

## Khác các control trước và giới hạn kết luận

- AP210/AP285: trọng số dòng/nhóm thay đổi estimand để tránh nhóm lặp chi phối.
  Macro ở đây cân đều **nguồn đủ lớp**, không cân group và không sửa fit weights.
- AP165/AP290: hoán vị source feature khi classifier đóng băng để kiểm độ nhạy
  dự đoán. Ở đây score đã cố định; không classifier, không fit, không permutation
  feature. Đảo thứ tự dòng chỉ là kiểm tính bất biến của metric.
- Pooled AUC cao có thể đến từ phân biệt nguồn thay vì độ khó nội nguồn. Macro
  không tự chứng minh tổng quát hóa sang nguồn chưa thấy; nguồn đơn lớp không
  có AUC nội nguồn để đánh giá. Cần score thật, split/group provenance và LOSO
  đúng giao thức trước khi kết luận thực nghiệm. Không đóng ô LOSO dựa trên ví dụ.
- Đếm cặp O(N_positive × N_negative), chỉ dành fixture audit nhỏ, không phải
  triển khai mở rộng production hay ước lượng bất định/statistical significance.
