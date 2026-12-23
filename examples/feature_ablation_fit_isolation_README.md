# Train-only feature ablation: regression offline (AP135)

Chạy bằng Python của repo, không cần encoder, dữ liệu thật, credential hay API:

```bash
.venv/bin/python -m pytest tests/test_feature_ablation.py tests/test_feature_ablation_fit_isolation.py tests/test_feature_ablation_paired_example.py tests/test_controlled_feature_ablation_notebook.py -q
```

`tests/test_feature_ablation_fit_isolation.py` dùng 9 hàng train / 4 hàng eval
synthetic, tách biệt ID, group và nội dung. Vector giả được tạo theo ID bằng RNG
seed 135, không lấy gold làm đầu vào. Head là LogisticRegression sklearn thật,
clone-compatible, ghi lại từng hàng và target đã fit; ba biến thể đều phải fit
đúng 9 ID train, mỗi clone một lần. Template đã fit riêng phải giữ nguyên trạng thái.

Các phép biến đổi eval độc lập và kết hợp:

- Hoán vị/thay target: coefficients, classes, train matrix, scaler, vocabulary
  và prediction giữ nguyên; accuracy có thể đổi (kiểm riêng trường hợp 1 → 0).
- Thêm nguồn chỉ có ở eval: vocabulary vẫn là `alpha`, `beta`; source one-hot
  unknown toàn zero theo hợp đồng hiện tại, không thêm cột unknown mới.
- Đổi phân bố manual feature cực lớn: chỉ eval matrix thay đổi; mean, variance,
  scale và số hàng scaler vẫn khớp phép fit độc lập trên train.
- Đảo thứ tự hàng eval và thứ tự chèn mapping: prediction/matrix khớp lại theo ID;
  không dựa vào thứ tự dict hay index DataFrame. Input frame, vector/mapping và
  template không bị mutate sau từng lần chạy.

## Ranh giới bằng chứng

Đây chỉ là regression chống leakage ở bước fit của
`run_embedding_feature_ablation`, không phải benchmark chất lượng router, không
chứng minh encoder upstream đã train-only, không audit dedup/nguồn dữ liệu thật,
không kết luận router không học thuộc nguồn. Source variant vẫn diagnostic-only.
Eval source/text có thể làm prediction thay đổi; chỉ fitted state phải bất biến.
Evaluator tin cậy không được tự refit/mutate head mà nó nhận.

Không đổi split/gold thật, threshold, notebook, ví dụ paired AP107 hoặc các job
đang chạy; không có đánh giá test thật. Checklist tuần 07 vẫn cần để mở phần đó.
