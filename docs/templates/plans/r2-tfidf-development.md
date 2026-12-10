# ROUTER-02/R2-TFIDF-DEVELOPMENT — train-only TF-IDF diagnostic fit

- Task/tuần: `ROUTER-02/R2-TFIDF-DEVELOPMENT`, tuần 03; trạng thái `PLANNED_FROZEN_PROTOCOL`.
- Mục tiếp theo sau R1-tree trong `weeks/week03.md`: router R2 dùng TF-IDF (word + char_wb n-grams) kết hợp 3 bộ phân loại nhị phân độc lập `LogisticRegression` cho từng tier.
- Chỉ phát triển nội bộ trên tập `train` (`train-only`). Không gọi provider/model API, không sinh nhãn mới, không sửa gold/dataset, không đọc dòng `val`/`test` vào quá trình fit/đánh giá và không tune tham số trên heldout.
- Inputs đã pin:
  - Resumable labels snapshot `be6cecaa17f440ca862282d0bcea1e0d`: `data/responses/resumable-labels-v1/snapshots/be6cecaa17f440ca862282d0bcea1e0d/labels.jsonl` (SHA256 `2c75dc8a2f91674c7d144a846bfab64097fa3b8e86667ecc8cd3d23201217e5b`).
  - Dataset registry V2: `data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl` (SHA256 `4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`).
- Phạm vi snapshot hiện hành: **344** dòng `train` có `label_status == "assigned"` thuộc **335** `group_id` duy nhất (phân bố nguồn: `vimathqa` 100, `vigsm8k` 89, `vnhsge` 83, `math_vi` 72; **0** dòng `val`/`test` được đưa vào xử lý).

## Contract decisions

**Training rows và targets.** Chỉ lọc các dòng `split == "train"` và `label_status == "assigned"`, khớp 1-1 theo `id` với `dataset.jsonl` V2 (kiểm khớp `source`, `split == "train"`, `group_id`, và `content_sha256 == question_content_sha256`). Duy nhất văn bản câu hỏi (`question`) được phép làm đầu vào mô hình; `id`, `source`, `split`, `group_id`, `gold`, `label` và các cột phản hồi không bao giờ là đặc trưng. Ba mục tiêu nhị phân độc lập là `correct_local` (186 đúng / 158 sai), `correct_flash` (338 đúng / 6 sai), và `correct_pro` (340 đúng / 4 sai); phân bố nhãn cheapest-correct tham khảo là `0: 186, 1: 154, 2: 3, 3: 1`. Đây là tập chẩn đoán nội bộ, không phải canonical label export và không có khẳng định khái quát hóa trên `val`/`test`.

**Kiến trúc `TfidfRouter` đóng băng.** Dùng biểu diễn TF-IDF kết hợp `word` n-gram (1–2) và `char_wb` n-gram (2–5) trên văn bản câu hỏi, nối với 3 bộ phân loại nhị phân `LogisticRegression` độc lập (một bộ cho mỗi tier `local`, `flash`, `pro`) với siêu tham số đóng băng: `C=1.0`, `class_weight=None`, `random_state=42`. Ngưỡng điều phối mặc định cố định là `tau=0.5` (chọn tier rẻ nhất có điểm `>= tau`, fallback về tier 2 `pro`). Điểm đầu ra là điểm xác suất chưa hiệu chuẩn (uncalibrated), không chuẩn hóa tổng bằng 1 giữa các tier và không ép đơn điệu theo tier.

**Giao thức kiểm chứng và so sánh.** Đánh giá out-of-fold bằng 5-fold `GroupKFold` gom nhóm nghiêm ngặt theo `group_id` (bắt buộc 0 `group_id` cắt ngang train/test ở mọi fold). Trên đúng cùng 5 fold đó, so sánh R2 TF-IDF OOF với:
- `B0_local` (luôn gọi tier 0),
- `B1_flash` (luôn gọi tier 1),
- `B2_pro` (luôn gọi tier 2),
- `R1_tree_group_oof` (`DecisionTreeRouter(max_depth=4, random_state=42)` chạy trên đúng cùng 5 fold).

Các chỉ số báo cáo gồm: per-tier ROC-AUC (`null` nếu một fold/tập chỉ có một lớp), accuracy, Brier score, độ chính xác tổng thể theo policy, phân bố tỷ lệ gọi tier, chi phí mô hình hóa tổng/trung bình từ `cost_usd_local`/`cost_usd_flash`/`cost_usd_pro` (ghi rõ là chi phí mô hình hóa, không phải hóa đơn thực tế), và độ trễ điều phối đơn câu (p50/p95/mean). Bảng quét ngưỡng (`threshold_sweep.csv`) trên OOF chỉ dùng cho mục đích quan sát chẩn đoán, không dùng để chọn ngưỡng trên heldout.

## Ownership

- Router implementation worker: sở hữu `src/routers/tfidf.py`, `tests/test_tfidf_router.py`.
- Audit/plan worker (`data_engineer` / `model_engineer`): sở hữu `docs/templates/plans/r2-tfidf-development.md` và `scripts/audit_r2_tfidf.py`.
- Coordinator: điều phối thực thi audit, nghiệm thu kết quả, cập nhật `docs/templates/{progress,next-steps}.md`, `weeks/week03.md` và report bàn giao.
- QA reviewer: chỉ đọc, kiểm tra contract, rò rỉ nhóm/split và bằng chứng đầu ra.

## Acceptance

1. Khớp toàn vẹn 344 dòng `train` `assigned` (335 nhóm) giữa `labels.jsonl` và `dataset.jsonl` V2; xác nhận 0 dòng `val`/`test` lọt vào khung huấn luyện/đánh giá và 0 `group_id` cắt ngang ở cả 5 fold `GroupKFold`.
2. Unit tests cho `TfidfRouter` xác nhận trích xuất word (1–2) + char_wb (2–5), 3 bộ `LogisticRegression` độc lập, xử lý an toàn fold đơn lớp, hình dạng/miền `[0, 1]` của `predict_proba` và không rò rỉ trường ngoài `question`.
3. `scripts/audit_r2_tfidf.py` chạy sạch với cấu hình đóng băng (`C=1.0`, `seed=42`, `tau=0.5`, `n_splits=5`), xuất đủ `audit.json`, `oof_predictions.csv`, `threshold_sweep.csv` với `allow_nan=False`, tách bạch chi phí mô hình hóa và giữ nguyên giới hạn train-only.
4. So sánh R2 TF-IDF OOF với B0/B1/B2 và R1-tree trên đúng cùng 5 fold; ghi nhận đầy đủ hạn chế mất cân bằng lớp ở `flash`/`pro` và chưa có kết luận heldout.
