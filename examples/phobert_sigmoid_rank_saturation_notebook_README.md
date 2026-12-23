# AP569 — notebook truy nguyên sigmoid/AUC offline

[Notebook](../notebooks/phobert_sigmoid_rank_saturation_offline.ipynb) gọi
`run_diagnostic` và `pair_counts` của [AP546](phobert_sigmoid_rank_saturation_offline.py),
không sao chép sigmoid, sửa production score, calibration hay threshold.
Xem [giải thích AP546](phobert_sigmoid_rank_saturation_README.md).

```bash
.venv/bin/python -m pytest tests/test_phobert_sigmoid_rank_saturation_offline.py tests/test_phobert_sigmoid_rank_saturation_notebook.py
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/phobert_sigmoid_rank_saturation_offline.ipynb
git diff --check
```

Run All từ kernel sạch ở root hoặc `notebooks/`; không tải checkpoint, tokenizer,
dataset hay gọi API. Test chạy kernel mới, chặn socket và import backend/download,
kiểm đối soát harness, ID/nhãn/score từng cặp, filter trả copy, dữ liệu hình và output.

## Đọc kết quả

- Manifest có seed `null` (fixture hằng, không ngẫu nhiên), fixture SHA-256 theo
  encoding AP546 và hash source; trạng thái `synthetic_only`/`not_reviewed`.
- 8 ID × 3 head = 24 hàng; 2 scenario × 3 head × 2 score = 12 summary;
  4 cặp chéo nhãn mỗi nhóm = 48 hàng trace. Correctness độc lập từng head,
  không phải nhãn routing. Filter `score_view(scenario, tier)` không pool AUC.
- Bảng trace nối positive/negative ID với score và cặp thuận/nghịch/hòa;
  tổng được kiểm bằng summary. AUC = (thuận + 0.5 × hòa chéo nhãn)/4,
  đối soát `sklearn.metrics.roc_auc_score` trong harness. Hòa cùng nhãn không
  thuộc mẫu số: saturation có 6 hòa tổng nhưng chỉ 4 hòa chéo nhãn.
- Hình 2 panel biểu diễn 4 logits phân biệt mỗi scenario, xác suất dùng chung
  cả 3 head. Các điểm saturation nằm ở 1 chính xác, không phải lỗi làm tròn bảng.
  Xác suất in 17 chữ số có nghĩa; không thêm epsilon/jitter để tạo rank giả.
- Control: AUC local/flash/pro = 1/0/0.5 cho cả logits và xác suất.
  Saturation: logits vẫn 1/0/0.5, xác suất 0.5/0.5/0.5. Vì vậy AUC có thể
  giảm, tăng hoặc không đổi, không có quy luật AUC luôn giảm.

## Phạm vi tuần 4 và minh họa tuần 8

Liên hệ [week04](../docs/templates/weeks/week04.md):27 (đánh giá simulator)
và :50 (AUC cùng metric router trên val): chỉ bổ sung kiểm độ tin cậy phép tính
AUC **offline**, không nghiệm thu simulator, checkpoint hay val thật. Không suy ra
suy giảm AUC PhoBERT thật hoặc tần suất saturation từ fixture. Không lặp AP562
weighted BCE, AP500 parity backend hoặc AP508 AUC/policy. Output đã lưu là minh
họa synthetic cho báo cáo tuần 8, không phải kết quả đánh giá thực nghiệm thật.
