# Tuần 3 (07/12 – 13/12): Khung đánh giá offline + Router cổ điển (R1–R3)

<!-- CONTINUOUS-BEGIN -->
**ROUTER-01 interface/simulator PREP và FEATURES-PREP — DONE trong phạm vi, 07/12/2026.** Đã kiểm trên 70 train IDs / 69 groups; Notebook38 clean 6/0/9 tables, Notebook39 7/0/7 tables; full suite 1.208 PASS; targeted QA 114 PASS; doc layout 17 PASS. Static render review đạt. Không fit/tune router, không đọc val/test, không có heldout metrics. Coverage giữ 70/2.008 train; provider attestation BLOCKED_EXTERNAL_EVIDENCE.

[Simulator report](../../2026-12-07/reports/084327-005618-router-simulator-preparation.md) · [Features report](../../2026-12-07/reports/084327-005863-question-features-preparation.md) · [Plan](../plans/offline-continuation.md).
<!-- CONTINUOUS-END -->


> **Trạng thái:** IN_PROGRESS cho tuần03. Hai checkpoint PREP đã đạt trong phạm vi interface/simulator và question features; R1/R2/R3, Pareto và heldout còn TODO. Xem [progress](../progress.md), [task](../next-steps.md) và hai report ở khối đầu.

**Mục tiêu:** một bộ mô phỏng (simulator) đánh giá router bất kỳ chỉ từ log; 3 router đầu tiên; đồ thị Pareto v1.

**Cài thêm:** `pip install scikit-learn matplotlib sentence-transformers`

**Code cần viết:**
```
src/routers/base.py        # interface Router
src/routers/rule.py        # R1
src/routers/tfidf.py       # R2
src/routers/embed.py       # R3
src/features.py            # feature thủ công dùng chung
eval/simulate.py           # chạy router trên log -> metrics
eval/plots.py              # Pareto, latency
```

---

## Ngày 1 (T2 07/12): Interface + simulator

- [x] `src/routers/base.py`: interface/P(correct) per tier và policy route có tests.
  ```python
  class Router:
      def fit(self, train_rows): ...
      def predict_proba(self, questions) -> np.ndarray  # shape (n, n_tiers): P(tầng t là đủ)
      def route(self, questions, threshold) -> list[int]  # tầng được chọn
  ```
  Quy ước route mặc định: chọn **tầng rẻ nhất** có P(đúng) ≥ τ, không có thì chọn Pro.
- [x] `eval/simulate.py`: replay chọn tier, completeness và per-question measured overhead đã có; khớp B2 trên train70.
  Output: DataFrame (τ, acc, cost, p50, p95, %tier0/1/2).
- [x] Kiểm tra simulator: policy ConstantPro khớp B2 tại τ=0/0,5/1 trên train70; đây là development replay.

## Ngày 2 (T3 08/12): R1 Rule-based

- [x] `src/features.py`: 22 fixed question-text fields đã trích và QA trên train70; char/whitespace counts không phải native token count.
- [ ] R1: luật if-else viết tay dựa trên EDA tuần 2, tinh chỉnh trên **train** (không nhìn val/test).
- [ ] Thêm R1-tree: Decision Tree depth ≤ 4 trên các feature trên. Luật dễ giải thích, hữu ích cho báo cáo.

## Ngày 3 (T4 09/12): R2 TF-IDF

- [ ] TF-IDF word (1–2 gram) + char (2–5 gram, `analyzer="char_wb"`) + Logistic Regression.
  Hai cách: (a) đa lớp nhãn 0/1/2/3; (b) một bộ phân loại nhị phân cho mỗi tầng: "tầng t có đúng không".
  **(b) tốt hơn** cho routing có ngưỡng, nên làm (b) làm chính, (a) để so sánh.
- [ ] Tách từ tiếng Việt: thử `underthesea` / `pyvi` cho word n-gram, so với không tách. Nối được với kiến thức các Lab trước.
- [ ] Tune `C`, class_weight trên val. Báo cáo AUC từng tầng.

## Ngày 4 (T5 10/12): R3 Embedding

- [ ] Encode toàn bộ câu một lần bằng `BAAI/bge-m3` (đa ngữ, hiểu tiếng Việt tốt; CPU ~3.000 câu mất vài phút), cache ra `data/processed/emb_bge-m3.npy`. Thử thêm `intfloat/multilingual-e5-base`.
- [ ] Trên embedding: LogReg, MLP (1 lớp ẩn), kNN (k = 10–30, P(đúng) = tỉ lệ hàng xóm mà tầng đó đúng).
- [ ] Ghép embedding + feature thủ công rồi so sánh.
- [ ] Đo **thời gian router** (encode 1 câu trên CPU), quan trọng cho latency end-to-end.

## Ngày 5 (T6 11/12): Pareto v1

- [ ] `eval/plots.py`: đồ thị Cost–Accuracy (mỗi router một đường theo τ, baseline là điểm, oracle là sao), Latency–Accuracy.
- [ ] Bảng trên **val**: AUC, APGR, CPT(50%), CPT(80%), acc @ chi phí bằng 30% của B2.
- [ ] Nhận xét: router nào gần oracle nhất? Có router nào thua B3 (ngẫu nhiên) không? Nếu có thì tìm hiểu vì sao.

## Ngày 6–7 (T7–CN 12–13/12): Củng cố

- [ ] Viết ghi chú phương pháp R1–R3 vào `docs/templates/notes/methods.md` (dùng lại cho chương 5 của báo cáo).
- [ ] Lưu model đã train (`joblib`) vào `models/` (gitignore) để proxy dùng ở tuần 6.
- [ ] Chuẩn bị dữ liệu cho PhoBERT trên Kaggle: upload `labels.jsonl` (train/val) thành Kaggle Dataset (private).
- [ ] docs/templates/progress.md.

---

## Bàn giao cuối tuần 3

| Bàn giao | Tiêu chí |
|---|---|
| `eval/simulate.py` | Tái tạo đúng B2 |
| R1, R2, R3 | Có kết quả trên val |
| Pareto v1 | `report/figures/pareto_v1.png` |
| Model đã lưu | `models/tfidf.joblib`, `models/embed_*.joblib` |

## Mẹo

- Tất cả hyperparameter tune trên **val**. Test chỉ chạy **một lần** ở tuần 6–7.
- Nếu dữ liệu nhãn 3 ít, gộp 2 và 3 thành "cần Pro".

**Quy ước Git:** chỉ local theo chỉ thị hiện hành; commit/push/merge khi người dùng yêu cầu lại.
