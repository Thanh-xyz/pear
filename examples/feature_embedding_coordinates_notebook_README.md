# AP409 — notebook tọa độ representation offline

Mở [notebook](../notebooks/feature_embedding_coordinates_offline.ipynb) từ repo
root hoặc `notebooks/`. Notebook chỉ gọi `run_example()` của
[AP324](feature_embedding_coordinates_README.md); không nhân bản harness, đổi
evaluator, threshold, gold hay membership. Ba file thiếu trong brief là đầu ra
cần tạo, không phải dependency chặn thực thi.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/feature_embedding_coordinates_offline.ipynb
.venv/bin/python -m pytest tests/test_feature_embedding_coordinates_notebook.py tests/test_feature_embedding_coordinates_offline.py -q
git diff --check
```

Seed 324, 24 train / 12 eval synthetic, permutation `(1,0,2)`, 18 fit thật.
Bảng ghép `variant,id` gồm original / synchronized / eval_only: 36 cặp ID,
preview 12 cặp, mặc định `not_reviewed`. Synchronized giữ dự đoán và xác suất
trong atol 1e-7, rtol 0; eval_only đảo cả 12 dự đoán mỗi variant, toy accuracy
100% → 0%. Hình có ba đường variant trong mỗi panel: delta accuracy đơn vị
điểm phần trăm và max delta xác suất đơn vị probability, cùng mẫu số 12 eval.
+source là diagnostic. Ba đường trùng nhau theo thiết kế fixture, không phải
thiếu variant trong hình.

Bảng scaler/vocabulary đối chiếu train-only; test ghi nhận trực tiếp đủ 12 lần
fit scaler (6 actual + 6 reference) và ma trận đầu vào. Kiểm thứ tự dòng/mapping
là bảng riêng 9 hàng, không đánh đồng với đổi tọa độ và không làm lại AP353.
Regression đảo thứ tự paired records độc lập, dùng oracle parity của ID, pin
fixture hash, kiểm membership và chặn socket/network trong lúc chạy notebook.
Output lưu một hình và các bảng; notebook không ghi artifact hay dataset.

Chỉ đóng kiểm soát representation offline của week07:25. Không phải chất lượng
embedding thật, không suy mọi thay đổi encoder là hoán vị, không thay AUC/APGR
hoặc nghiệm thu toàn ô ablation held-out. Usage/cost giữ null.
