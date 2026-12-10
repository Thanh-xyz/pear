# Báo cáo đợt thực hiện: `ROUTER-03/R3-EMBED-PREP`, `EVAL-01/PARETO-PLOTS-V1` & Khôi phục Local `http_500`

- **Run:** `094832-865349-r3-embed-and-pareto-v1-prep`
- **Ngày giờ (VN):** `2026-12-10 09:48:32+07:00`
- **Nhánh Git (local):** `main` (chưa commit/push/merge)
- **Phạm vi:**
  1. `ROUTER-03/R3-EMBED-PREP` (Tuần 3 offline): triển khai `EmbeddingRouter` (`src/routers/embed.py`) + 47 unit tests (`tests/test_embed_router.py`).
  2. `EVAL-01/PARETO-PLOTS-V1` (Tuần 3 offline): triển khai `eval/plots.py` + 7 unit tests (`tests/test_eval_plots.py`) và tạo bộ artifact Pareto v1 chẩn đoán trên 344 nhãn `train` OOF (`data/processed/audits/2026-12-10/pareto-v1-train344/`).
  3. `LABEL-01` (Tuần 2 online): bổ sung nhánh khôi phục có kiểm toán cho local Ollama `http_500` trong `src/collection_local_recovery.py` + unit test hồi quy; thực thi gỡ chặn chunk 36 thành công (`manual_blocked=False`), sau đó chạy thử chunk 37 và ghi nhận `vimathqa-vimathqa_train_v1-755/local` lặp lại `http_500` (`attempt=f5d146c890854e96a4dd5adf298499af`).

---

## 1. Kết quả đã xác minh

### A. `ROUTER-03/R3-EMBED-PREP` — DONE scoped (chưa tải model HF / chưa fit trên dataset)
- **`src/routers/embed.py`**:
  - Tuân thủ đầy đủ giao diện `Router` (`src/routers/base.py`) và tương đương `TfidfRouter` (`fit`, `predict_proba`, `route`, `save`, `load`).
  - Hỗ trợ 3 head phân loại nhị phân độc lập theo từng tầng: `logreg`, `mlp`, `knn`.
  - Hỗ trợ `use_manual_features=True`: trích 22 đặc trưng câu hỏi từ `src/features.py`, chuẩn hóa `StandardScaler` chỉ fit trong `fit()`, ghép với embedding đã L2-normalize (có bảo vệ vector chuẩn 0).
  - Cơ chế `encoder` và `embedding_cache` (`load_embedding_cache`) cắm ngoài — 0 lượt tải HuggingFace trong unit tests; an toàn khi một tầng chỉ có 1 lớp; `save`/`load` qua `joblib` không pickle `encoder`/`embedding_cache`.
- **`tests/test_embed_router.py`**: **47/47 PASS**.

### B. `EVAL-01/PARETO-PLOTS-V1` — DONE scoped train344 (diagnostic only, 0 val/test)
- **`eval/plots.py`** + **`tests/test_eval_plots.py`** (**7/7 PASS**):
  - Tính `compute_oracle_baseline` và `compute_pareto_metrics` (`apgr`, `apgr_observed_span`, `cpt_50`, `cpt_80`, `acc_at_30pct_b2_cost`).
  - Vẽ `plot_cost_accuracy_pareto` và `plot_latency_accuracy_pareto` bằng `matplotlib` chế độ `Agg` headless.
  - CLI `python3 -m eval.plots` xuất `pareto_summary.json` (`allow_nan=False`), `cost_accuracy_pareto.png` và `latency_accuracy_pareto.png`.
- **Artifact chính thức (`data/processed/audits/2026-12-10/pareto-v1-train344/`):**
  - Phạm vi: `split="train"`, `scope_rows=344`, `diagnostic_only=true`, `cost_basis="modeled_non_billed"` (chi phí thực tế/phần cứng là `unknown`).
  - **Oracle (344 train):** `343/344 = 99,71%`, modeled cost `$0,03899528`, mean latency `27,12 s`, phân bổ tầng Local/Flash/Pro = `186 / 154 / 4`.
  - **Baselines (344 train):**
    - `B0_local`: `186/344 (54,07%)`, `$0,00`, `10,17 s`
    - `B1_flash`: `338/344 (98,26%)`, `$0,06737790`, `45,85 s`
    - `B2_pro`: `340/344 (98,84%)`, `$0,13936438`, `14,99 s`
  - **R2 TF-IDF (5-fold GroupKFold OOF, 19 điểm ngưỡng $\tau$):**
    - `APGR`: **0,7537** (`apgr_observed_span`: `0,5043`)
    - `CPT(50%)`: **0,2896** (28,96% chi phí B2)
    - `CPT(80%)`: **0,4364** (43,64% chi phí B2)
    - `Acc @ 30% B2 cost`: **82,27%** (`0,822674`)

### C. `LABEL-01` — Gỡ chặn chunk 36 thành công; chunk 37 tái phát local `http_500` trên cùng 1 slot
- Bổ sung nhánh khôi phục có kiểm toán cho `attempt["reason"] == "http_500"` trong `src/collection_local_recovery.py` (chỉ áp dụng `tier="local"`, `state="uncertain"`, `http.status_code=500`, `cost_usd=0`, không có native body, journal Ollama đơn PID có đủ chuỗi `POST /api/chat 500 -> cancel task -> slot release -> all slots are idle`, giữ nguyên toàn bộ history/counters).
- Người dùng chạy `recover_chunk36_host.sh` thành công: ledger chuyển `manual_blocked=False`, `969` complete / `7.806` pending / `0` uncertain.
- Tạo `op-proof-chunk37.json` (`sha256: 3cfd91683337b9c37f1d6f34a10c437fd6cd6c781421685c8cc689c6006bf906`) và chạy chunk 37 (`session=d27a890eb4d747a2a9519e401cdab6d7`, 21,1s, 0 lỗi cloud): Ollama tiếp tục trả `http_500` trên **đúng cùng slot `vimathqa-vimathqa_train_v1-755/local`** (`attempt=f5d146c890854e96a4dd5adf298499af`).
- Trạng thái `LABEL-01`: vẫn giữ **344/2.995 nhãn** (`0: 186 / 1: 154 / 2: 3 / 3: 1`, `2.651 unknown`, `83 findings`, `969` completed responses / `7.805` pending + `1` uncertain, `manual_blocked=True`). Snapshot mới nhất: `data/responses/resumable-labels-v1/snapshots/6eeef19ecc844c0b81e14ebd62acf22e` (`label_sha256: 2c75dc8a...` không đổi).

---

## 2. Kiểm chứng & QA độc lập

- **Pytest kết hợp:** **136/136 PASS (4,42s)** trên 6 bộ test (`test_embed_router.py`, `test_eval_plots.py`, `test_tfidf_router.py`, `test_collection_local_recovery.py`, `test_collection_extended_supervise.py`, `test_worker_orchestrator.py`).
- **QA độc lập read-only (`Independent QA Reviewer (R3 & Pareto v1)`):** **PASS_WITH_WARNINGS** (0 CRITICAL, 0 HIGH, 1 MEDIUM, 4 LOW):
  - Tái tính độc lập toàn bộ `apgr`, `apgr_observed_span`, `cpt_50`, `cpt_80`, `acc_at_30pct_b2_cost`, `Oracle` và `B0/B1/B2` latency: sai khác `<= 7.11e-15`.
  - Finding **MEDIUM** (`tests/test_collection_local_recovery.py:234` có dòng trống thừa cuối file làm `git diff --check` báo lỗi) đã được sửa ngay trước khi đóng báo cáo.
  - 4 ghi nhận **LOW** giữ cho vòng tối ưu sau: (1) cửa sổ đọc journal trong `propose()` `[-5, +100]s` hẹp hơn biên `185s` của `validate_cancel()` (an toàn fail-closed); (2) nhãn trục X của `plot_cost_accuracy_pareto` đang cố định chữ `Train OOF Diagnostic`; (3) một vài nhãn `τ` hơi chồng nhẹ với điểm `B0_local`/`B1_flash`; (4) `compute_oracle_baseline` kiểm kiểu `bool`/`np.bool_`.

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:**
  - Toàn bộ số liệu Pareto v1 hiện tại là **chẩn đoán trên 344 nhãn `train` OOF** (`diagnostic_only=true`), không phải kết quả `val`/`test` hay suy rộng heldout.
  - `EmbeddingRouter` chưa chạy encode thực tế trên `BAAI/bge-m3` / `intfloat/multilingual-e5-base` (chờ quyết định cài `sentence-transformers` hoặc chạy trên Kaggle/GPU).
  - `LABEL-01` đang bị chặn lặp lại bởi local Ollama `http_500` trên slot `vimathqa-vimathqa_train_v1-755/local` (đã có 2 attempt trong lịch sử); cần chẩn đoán log Ollama trên máy host (hoặc restart `ollama.service`) trước khi mở tiếp chunk 38+.
- **Bước tiếp theo đề xuất:**
  1. Chẩn đoán nguyên nhân Ollama trả `500` lặp lại trên `vimathqa-vimathqa_train_v1-755/local` (xem `journalctl --user -u ollama.service -n 80` trên host) để quyết định cách xử lý an toàn.
  2. Tuần 3 offline: bổ sung ghi chú phương pháp R1–R3 vào `docs/templates/notes/methods.md`, hoặc chạy thử `EmbeddingRouter` với encoder thực tế / tách từ tiếng Việt cho R2.
  3. Chỉ commit/push/merge khi người dùng yêu cầu.
