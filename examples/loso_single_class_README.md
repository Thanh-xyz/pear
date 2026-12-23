# LOSO một lớp — ví dụ synthetic/offline (AP419)

Chạy từ root repo, không API, không nhãn val/test thật:

```bash
.venv/bin/python -m examples.loso_single_class_offline --output-dir data/processed/autopilot/20261222-sol2/artifacts/AP419
.venv/bin/python -m pytest tests/test_loso_single_class_offline.py
```

Fixture hoàn toàn synthetic: bốn nguồn, 28 dòng, ID/group riêng biệt. Target
nhị phân được bịa cho ví dụ, **không phải định nghĩa nhãn routing ba tầng**.
Mỗi fold gọi helper LOSO hiện có; StandardScaler + LogisticRegression mới được
fit chỉ trên ba nguồn train. Không cân bằng lại train theo nhãn eval, không chọn
threshold, không sửa split. Report giữ thành viên train/eval, dòng fit, điểm
dự đoán, số lớp và hash, seed mặc định 419.

## Miền xác định và mẫu số

- Nguồn A có 4 âm, B có 6 dương: ROC AUC fold là JSON `null`, lý do
  `single_class_evaluation`. Thiếu cặp dương–âm nên AUC không xác định, không
  phải 0 hoặc 1, cũng không phải model sai.
- C có 8 dòng và D có 10 dòng, mỗi fold đủ hai lớp: AUC đối chiếu sklearn.
- Tổng hợp luôn công bố 4 fold/28 dòng; AUC hợp lệ 2 fold/18 dòng, không xác
  định 2 fold/10 dòng. Coverage fold 2/4 khác coverage dòng 18/28.
- `macro_valid_fold_auc` là trung bình **không trọng số** của 2 fold hợp lệ;
  không điền null bằng 0 và không giấu 2 fold bị loại khỏi mẫu số. Nếu không
  fold nào hợp lệ, macro là null với `no_valid_auc_folds`.
- `pooled_oof_auc` dùng đủ 28 dự đoán OOF, bao gồm các nguồn một lớp. Nó có
  cả so sánh cặp khác nguồn và điểm từ các model fit khác nhau; không phải
  trung bình AUC fold, không thay thế macro và không cứu miền xác định của
  fold một lớp. Fixture là nhân chứng hai số khác nhau; regression kiểm điều này.

Đây chỉ đóng kiểm thử miền xác định/mẫu số và giới hạn diễn giải offline.
**Chưa đóng nghiệm thu LOSO trên dữ liệu thật**, không chứng minh tổng quát hóa,
không kết luận chất lượng hay so sánh nguồn thực. Usage/cost chưa đo để null.
