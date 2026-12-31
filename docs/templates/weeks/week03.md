# Tuần 3 (07/12 – 13/12): Khung đánh giá offline + Router cổ điển (R1–R3)

<!-- R2-TFIDF-BEGIN -->
**`ROUTER-02/R2-VI-TOKENIZER` & `ROUTER-03/DIAGNOSTIC-MODEL-EXPORT` — DONE scoped `train394` (173/173 pytest PASS, QA độc lập PASS), 12/12/2026.** Bổ sung `word_tokenizer="pyvi"` vào `TfidfRouter` (`pyvi` tăng token ghép `_` từ `161 -> 2.781`, cải thiện nhẹ `Acc@30%B2` `82,23% -> 83,25%` binary & `CPT-50` `0,2228 -> 0,2193`, còn `raw` giữ `Local AUC 0,6785` & `APGR 0,7646`); thêm `models/` vào `.gitignore` và xuất 5 file `models/*.joblib` chẩn đoán trên `train394` (`all_roundtrip_parity_ok=true`, `0 val/test`). [Report](../../2026-12-12/reports/220142-685129-r2-vi-tokenizer-and-diagnostic-models-train394.md).

**`ROUTER-03/R3-MLP-CALIBRATION` — DONE scoped train366 (185/185 pytest PASS), 10/12/2026.** Bổ sung `calibration="sigmoid"|"isotonic"` vào `EmbeddingRouter`; Platt scaling giảm Local ECE **16,4×** (`0,3035 -> 0,0185`), Brier `-29,0%` (`0,3322 -> 0,2359`), nâng APGR `+0,0578` (`0,6861 -> 0,7439`) và mở khóa **CPT-80 tốt nhất `0,3829`** (vs `None` uncal, `0,4349` R2, `0,4390` R3-knn20). Đã cập nhật [methods.md](../notes/methods.md). [Report](../../2026-12-10/reports/111520-088782-r3-mlp-calibration-train366.md).

**`ROUTER-03/R3-BGE-M3-BENCHMARK` — DONE scoped train358 (161/161 pytest PASS), 10/12/2026.** Đã chạy `scripts/audit_r3_embed.py` trên `emb_bge-m3.npy` thực (2.995×1.024, Kaggle T4 p50 `20,98 ms` / CPU `332,89 ms`) so sánh 8 router cùng 5-fold GroupKFold OOF (`n=358` train, 0 val/test): `R3_bge_knn20` dẫn đầu Pareto (**APGR `0,7601`**, **CPT-80 `0,3699`**), `R3_bge_mlp` dẫn đầu AUC cả 3 tầng (`0,6832 / 0,5985 / 0,6610`) & Acc@0.5 (**80,73%**), `R2_tfidf_binary` (`0,7562` / `83,24%`), `R1_tree` (`0,7161`). [Report](../../2026-12-10/reports/104928-297630-r3-bge-m3-benchmark-train358.md).

**`KAGGLE-PREP-01` — DONE scoped (161/161 pytest PASS), 10/12/2026.** Tạo `scripts/prepare_kaggle_bundle.py` (9/9 tests PASS), gói `data/processed/audits/2026-12-10/kaggle-bundle-v1/` (2.995 câu hỏi metadata-only + 344 train diagnostic, 0 val/test) và 2 notebook GPU Kaggle (`notebooks/kaggle_encode_bge_m3.ipynb`, `notebooks/kaggle_train_phobert_template.ipynb`). [Report](../../2026-12-10/reports/100545-544809-kaggle-prep-and-local-http500-defer.md).

**ROUTER-02/R2-MULTICLASS-COMPARISON & DOCS-01/METHODS-NOTES-R1-R3 — DONE scoped (151/151 pytest PASS), 10/12/2026.** Đã bổ sung `mode="multiclass"` vào `src/routers/tfidf.py` và đối chiếu 5-fold GroupKFold OOF 344 train (`binary` APGR `0,7537` / `CPT80 0,4364` / `Acc@30%B2 82,27%` vs `multiclass` APGR `0,7513` / `CPT80 0,3980` / `Acc@30%B2 80,81%`), hoàn tất [methods.md](../notes/methods.md) (227 dòng). [Report](../../2026-12-10/reports/095630-830794-r2-multiclass-and-methods-notes.md).

**ROUTER-03/R3-EMBED-PREP & EVAL-01/PARETO-PLOTS-V1 — DONE scoped (136/136 pytest PASS, QA PASS_WITH_WARNINGS), 10/12/2026.** Đã triển khai `src/routers/embed.py` (`EmbeddingRouter` với `logreg`/`mlp`/`knn`, 22 features, offline cache/encoder, 47 tests) và `eval/plots.py` (7 tests) + tạo bộ artifact Pareto v1 chẩn đoán trên 344 train OOF (`APGR=0,7537`, `CPT50=0,2896`, `CPT80=0,4364`, `Acc@30%B2=82,27%`, `Oracle=343/344 = 99,71%`, modeled `$0,0390`, 0 val/test). [Report R3+Pareto](../../2026-12-10/reports/094832-865349-r3-embed-and-pareto-v1-prep.md).

**ROUTER-02/R2-TFIDF-DEVELOPMENT — DONE scoped train344 (QA PASS), 10/12/2026.** `TfidfRouter` (`word` 1–2 gram + `char_wb` 2–5 gram + 3 `LogisticRegression` nhị phân độc lập, `C=1.0`, `seed=42`, `tau=0.5`) trên 344 nhãn train / 335 nhóm (5-fold GroupKFold OOF, 0 val/test, 0 rò rỉ nhóm): **256/344 (74,42%)**, modeled cost **$0,02975** vs R1-tree `241/344 (70,06%)`, B0 `186/344 (54,07%)`, B1 `338/344 (98,26%, $0,06738)`, B2 `340/344 (98,84%, $0,13936)`; Local AUC **0,6343**, Flash `0,3368`, Pro `0,6140`; CPU latency p50 `1,50 ms`. **141/141 pytest PASS**, QA độc lập **PASS** (0 CRITICAL/HIGH/MEDIUM). Còn tách từ tiếng Việt, so sánh đa lớp (a) và tune `val`. [Plan](../plans/r2-tfidf-development.md) · [Report](../../2026-12-10/reports/093416-658707-r2-tfidf-development-train344.md).
<!-- R2-TFIDF-END -->

**Ưu tiên hiện hành 08/12/2026:** LABEL trước R2/R3; R1 rules/tree DONE scoped train70. Hiện **113/2.995 nhãn, 2.882 unknown**; đợt mới thu 24 responses / 8 train IDs, không block/cooldown. Giữ 3 incomplete cũ + 1 vector output unknown. [Checkpoint](../../2026-12-08/reports/133752-495347-label-collection-continuation.md) · [tuần02](week02.md). Các số 70/79/99/106 trong report cũ là snapshot lịch sử.

**Đối soát task 07/12:** [report](../../2026-12-07/reports/140503-319987-partial-task-closeout.md). Ưu tiên khép output LABEL train70 trước R2 đã thực hiện; R1 rules/tree DONE scoped, full router/heldout còn chờ labels phù hợp.

<!-- R1-DEV-BEGIN -->
**ROUTER-01/R1-DEVELOPMENT — DONE scoped, 07/12/2026.** Fixed heuristic v1 was frozen before replay; no fitted probabilities, project model/API, tuning or heldout. [Plan](../plans/r1-rule-development.md) · [Report](../../2026-12-07/reports/105225-838134-r1-rule-development.md).
Independent actual QA PASS within 70 train IDs/69 groups: R1 61/70 (Local11/Flash48/Pro11), B0 35/70, B1 67/70, B2 68/70. R1 modeled total/mean cost $0.01649515/$0.000235645 per question; B1 $0.01571869/$0.0002245527. QA verified 11/35/11/13 rule counts, 210 response slots, source/rule summaries, 70 overhead samples, 8 CSVs and source pin integrity. R1 is worse than B1 on observed accuracy and modeled total cost; keep v1 frozen. Notebook40 clean Run All/root saved-output and visual QA PASS: 7 code/0 errors/9 tables/1 figure; render 1600×7000 checked. Fullsuite final 1,264 tests PASS/11.42s; final source freeze 111/0 drift; final doc/navigation checks 17 PASS/0. Cost is modeled, billing/hardware unknown; train replay is not generalization evidence. [Actual QA](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/agent-qa-actual.json) · [Notebook review](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/notebook-output-review.json) · [Fullsuite](../../../data/processed/audits/2026-12-07/105225-838134-r1-rule-development/pytest-full-final2.json).
<!-- R1-DEV-END -->

<!-- R1-TREE-BEGIN -->
**ROUTER-01/R1-TREE-DEVELOPMENT — DONE scoped train70, 07/12/2026.** Ba cây độc lập depth4/seed42, 22 question-text features, 70 train IDs /69 nhóm /210 targets. Dispatch τ=0,5: in-sample **63/70**, GroupKFold OOF **50/70** (Local46/Flash23/Pro1), B1 Flash **67/70**, B2 Pro **68/70**. OOF modeled total **$0.00630466**, B1 **$0.01571869**; giảm chi phí đi kèm giảm độ chính xác. Nhãn vẫn diagnostic/noncanonical; Pro chỉ có hai negative, billing/hardware unknown. Chưa tune hoặc đánh giá heldout.

**Kiểm chứng:** independent actual QA khớp 420 scores, tám bảng, năm fold không giao nhóm và model roundtrip; saved-output QA khớp chín bảng/một PNG. Fullsuite **1.287 PASS /14,01s**; Notebook41 final clean **7 code /0 errors /9 bảng /1 chart /2,384s**, exact shared/saved/CLI parity dưới network deny, kernel shutdown đạt. Coordinator xem ba render panels. Snapshot 3.210 paths: 3.206 giữ hash, bốn thay đổi đúng scope, không missing/unexpected; 105 source freeze pins không drift. Initial test/presentation traces giữ riêng; các findings đã đóng. Documentation/navigation **17 PASS /0,20s**; final link/diff/readback ghi trong verification.

[Plan](../plans/r1-tree-development.md) · [Report](../../2026-12-07/reports/134616-563024-r1-tree-development-closeout.md) · [Notebook41](../../../notebooks/41_r1_tree_development.ipynb) · [Audit](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/analysis/audit.json) · [Actual QA](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-actual.json) · [Notebook QA](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/qa-notebook.json) · [Verification](../../../data/processed/audits/2026-12-07/134616-563024-r1-tree-development-closeout/verification.json).

**Còn lại:** coverage 70/2.008 train; còn 1.938 train /493 val /494 test. Provider attestation BLOCKED_EXTERNAL_EVIDENCE. Bước offline tiếp là R2 TF-IDF development với protocol đóng băng trước fit; heldout/tuning chờ dữ liệu/nhãn phù hợp. Project API/generation mới bằng 0; chỉ local, bảo toàn thay đổi trước phiên; chưa stage/commit/push/merge.
**Final-check checkpoint:** link/hash đạt; driver ban đầu gán nhầm `git diff --no-index --check` exit1 là lỗi dù diagnostic rỗng. Đã sửa diễn giải exit code và kiểm lại đạt, giữ trace trong verification-initial-driver.json. Git thực tế là `5010090` (docs commit sau PR#8), đồng bộ origin/main; không có Git mutation trong phiên.
<!-- R1-TREE-END -->

<!-- CONTINUOUS-BEGIN -->
**ROUTER-01 interface/simulator PREP và FEATURES-PREP — DONE trong phạm vi, 07/12/2026.** Đã kiểm trên 70 train IDs / 69 groups; Notebook38 clean 6/0/9 tables, Notebook39 7/0/7 tables; full suite 1.208 PASS; targeted QA 114 PASS; doc layout 17 PASS. Static render review đạt. Không fit/tune router, không đọc val/test, không có heldout metrics. Coverage giữ 70/2.008 train; provider attestation BLOCKED_EXTERNAL_EVIDENCE.

[Simulator report](../../2026-12-07/reports/084327-005618-router-simulator-preparation.md) · [Features report](../../2026-12-07/reports/084327-005863-question-features-preparation.md) · [Plan](../plans/offline-continuation.md).
<!-- CONTINUOUS-END -->


> **Trạng thái:** IN_PROGRESS cho tuần03. Hai checkpoint PREP đã đạt trong phạm vi interface/simulator và question features; R1 rules/tree đã đạt scoped train70; R2/R3, Pareto và heldout còn TODO. Xem [progress](../progress.md), [task](../next-steps.md) và hai report ở khối đầu.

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
- [x] R1 fixed rules: freeze trước replay; kết quả 61/70, dưới B1 67/70; không retune. [Report](../../2026-12-07/reports/105225-838134-r1-rule-development.md).
- [x] R1-tree development DONE scoped (63/70 in-sample;50/70 GroupOOF;Notebook41/QA đạt): 3 cây độc lập per-tier, depth ≤ 4 trên 22 question-text features; train70 diagnostic targets only. Không tune/heldout. [Plan](../plans/r1-tree-development.md).

## Ngày 3 (T4 09/12): R2 TF-IDF

- [x] TF-IDF word (1–2 gram) + char (2–5 gram, `analyzer="char_wb"`) + Logistic Regression. _(31/12: chạy `scripts/eval_tfidf_router_val.py`; `docs/2026-12-31/reports/cache-theta-tfidf.md`)_
  Hai cách: (a) đa lớp nhãn 0/1/2/3; (b) một bộ phân loại nhị phân cho mỗi tầng: "tầng t có đúng không".
  **(b) tốt hơn** cho routing có ngưỡng, nên làm (b) làm chính, (a) để so sánh.
- [x] Tách từ tiếng Việt: đã thử `pyvi` cho word n-gram so với không tách trên `train394` OOF (`word_tokenizer="pyvi"` trong `TfidfRouter`); còn tùy chọn `underthesea` nếu cần.
- [x] Tune `C`, class_weight trên val. Báo cáo AUC từng tầng. _(31/12: C=0,01 trên val; AUC local 0,643/flash 0,537/pro 0,462)_

## Ngày 4 (T5 10/12): R3 Embedding

- [x] Encode toàn bộ câu một lần bằng `BAAI/bge-m3` (đa ngữ, hiểu tiếng Việt tốt; Kaggle Tesla T4 52,02s cho 2.995 câu), cache ra `data/processed/emb_bge-m3.npy`. (Còn tùy chọn `intfloat/multilingual-e5-base`.)
- [x] Trên embedding: LogReg, MLP (1 lớp ẩn), kNN (`k=20`) — đã benchmark 5-fold GroupKFold OOF trên 358 train.
- [x] Ghép embedding + 22 feature thủ công rồi so sánh (`+feat` giảm nhẹ APGR/AUC trên `n=358`).
- [x] Đo **thời gian router** (encode 1 câu trên GPU T4 p50 `20,98 ms` / CPU p50 `332,89 ms`, classifier CPU `0,47–4,21 ms`).

## Ngày 5 (T6 11/12): Pareto v1

- [ ] `eval/plots.py`: đồ thị Cost–Accuracy (mỗi router một đường theo τ, baseline là điểm, oracle là sao), Latency–Accuracy.
- [ ] Bảng trên **val**: AUC, APGR, CPT(50%), CPT(80%), acc @ chi phí bằng 30% của B2.
- [ ] Nhận xét: router nào gần oracle nhất? Có router nào thua B3 (ngẫu nhiên) không? Nếu có thì tìm hiểu vì sao.

## Ngày 6–7 (T7–CN 12–13/12): Củng cố

- [x] Viết ghi chú phương pháp R1–R3 vào `docs/templates/notes/methods.md` (dùng lại cho chương 5 của báo cáo).
- [x] Lưu model đã train (`joblib`) vào `models/` (gitignore) — đã xuất 5 file chẩn đoán trên `train394` kèm `models/manifest.json` (sẽ re-export bản chính thức sau khi tune `val`).
- [x] Chuẩn bị dữ liệu cho PhoBERT trên Kaggle: upload `labels.jsonl` (train/val) thành Kaggle Dataset (private). _(31/12: dataset private `nlp-math-router` đã dùng để train trên Kaggle)_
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
