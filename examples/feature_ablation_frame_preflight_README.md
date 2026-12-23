# AP514 — frame preflight offline

`run_embedding_feature_ablation` yêu cầu `train_df` và `eval_df` là
`pandas.DataFrame`; subclass hợp lệ được chấp nhận. Hai kiểu được kiểm trước
khi đọc `columns`, `empty` hoặc `copy` của bất kỳ frame nào. Container khác
không được tự chuyển đổi; `TypeError` ổn định nêu `train_df` hoặc `eval_df`
(train được kiểm trước khi cả hai sai).

Kiểm synthetic, không API hoặc dữ liệu thật:

```bash
.venv/bin/python -m pytest tests/test_feature_ablation_frame_preflight.py tests/test_feature_ablation.py tests/test_feature_ablation_column_contract.py tests/test_feature_ablation_embedding_mapping.py tests/test_feature_evaluator_preflight.py tests/test_feature_ablation_seed_preflight.py -q
```

Test mới bao phủ None, list record, dict cột, Series, ndarray, fake frame có
thuộc tính ném lỗi ở cả hai phía. Peer DataFrame có thuộc tính chặn truy cập
chứng minh phải kiểm cả hai kiểu trước khi đọc frame. Spy chặn extraction,
scaler fit/fit_transform, clone, classifier.fit và evaluator. Subclass train,
eval hoặc cả hai giữ nguyên ba biến thể, schema, ma trận, seed, vocabulary và
số dòng so với DataFrame chuẩn, kể cả khi eval không có target.

Phạm vi này đóng **phần tiền điều kiện offline** của ô feature ablation
week07:25 (embedding đơn / +feature thủ công / +nguồn), không đóng kết quả
held-out hoặc kết luận chất lượng feature. Không đổi kiểm cột, overlap,
tập rỗng, embeddings, seed, callback hoặc thuật toán. Không chỉnh nhãn,
split hay threshold thật. Coordinator vẫn phải review độc lập và cập nhật
checklist chung; worker không ghi templates.
