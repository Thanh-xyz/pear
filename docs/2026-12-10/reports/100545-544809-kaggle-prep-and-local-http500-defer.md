# Báo cáo đợt thực hiện: `KAGGLE-PREP-01` & Cơ chế `propose-defer` cho Local `http_500` lặp lại

- **Run:** `100545-544809-kaggle-prep-and-local-http500-defer`
- **Ngày giờ (VN):** `2026-12-10 10:05:45+07:00`
- **Nhánh Git (local):** `main` (chưa commit/push/merge)
- **Phạm vi:**
  1. **Nhánh A (`LABEL-01/LOCAL-HTTP500-DEFER`):** Bổ sung cơ chế hoãn có kiểm toán (`propose-defer` / `apply`) cho slot local Ollama trả `http_500` lặp lại $\ge 2$ lần trên cùng `slot_key` (`src/collection_local_recovery.py`, `scripts/collect_labels_extended.py`, `tests/test_collection_local_recovery.py`), không chạm bất kỳ file nào trong `runtime_pins`.
  2. **Nhánh B (`KAGGLE-PREP-01`):** Triển khai `scripts/prepare_kaggle_bundle.py`, 9 unit tests (`tests/test_prepare_kaggle_bundle.py`), tạo gói dữ liệu `data/processed/audits/2026-12-10/kaggle-bundle-v1/` (2.995 câu hỏi không kèm đáp án/nhãn + 344 nhãn `train` chẩn đoán, 0 `val`/`test`), và tạo 2 notebook mẫu sẵn sàng chạy trên GPU Kaggle (`notebooks/kaggle_encode_bge_m3.ipynb`, `notebooks/kaggle_train_phobert_template.ipynb`).

---

## 1. Kết quả đã xác minh

### A. `LABEL-01/LOCAL-HTTP500-DEFER` — DONE implementation (chờ người dùng chạy `defer_chunk37_host.sh` trên host)
- **`src/collection_local_recovery.py` & `scripts/collect_labels_extended.py`:**
  - Thêm `_defer_evidence(...)`, `propose(..., defer_repeated_http_500=True)` và lệnh CLI `propose-defer`.
  - **Bất biến fail-closed:**
    - Chỉ áp dụng cho `tier == "local"`, `state == "uncertain"`, `reason == "http_500"`, `response is None`, `http.status_code == 500`, `cost_usd == 0`, không có native transport body.
    - Bắt buộc có **$\ge 2$ attempt `http_500` liên tiếp** cho cùng `slot_key` (từ chối nếu mới lỗi 1 lần hoặc có attempt khác `http_500`).
    - Đọc lại `journalctl --user -u ollama.service` tại cả `propose-defer` lẫn `apply` (cửa sổ `[-5, +190]s`) để xác minh chuỗi `POST /api/chat 500 -> cancel task -> slot release -> all slots are idle`.
    - Chỉ đổi cột `slots.status` sang `deferred_local_http_500` (`reason = repeated_local_http_500_deferred`), giữ nguyên toàn bộ `attempts`, `http`, `meta`, `stopped_chunks`, `plan.json`, `slots.json`; câu hỏi tiếp tục giữ `unknown` (không coi là nhãn `3`), đồng thời mở `manual_blocked = False` để thu tiếp `7.805` slot còn lại.
- **Script chạy trên host:** `data/processed/audits/2026-12-10/label-recovery-and-status/defer_chunk37_host.sh` (cho `attempt=f5d146c890854e96a4dd5adf298499af`, `vimathqa-vimathqa_train_v1-755/local`).
- **Trạng thái ledger hiện tại (trước khi chạy host script):** `manual_blocked = True`, `complete = 969`, `pending = 7805`, `uncertain = 1`.

### B. `KAGGLE-PREP-01` — DONE scoped (chưa chạy trên GPU Kaggle)
- **`scripts/prepare_kaggle_bundle.py`** + **`tests/test_prepare_kaggle_bundle.py`** (**9/9 PASS**):
  - Đọc `data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl` (`sha256: 4fc89fd8...`) và snapshot nhãn `be6cecaa...` (`sha256: 2c75dc8a...`).
  - Xuất `data/processed/audits/2026-12-10/kaggle-bundle-v1/`:
    - `questions_all.jsonl` (`sha256: 6f1e3e72...`): **2.995** câu hỏi / **2.932** nhóm (`train: 2008`, `val: 493`, `test: 494`; `vigsm8k: 1000`, `math_vi: 900`, `vimathqa: 900`, `vnhsge: 195`) — chỉ chứa `id`, `split`, `source`, `group_id`, `question` (0 `gold`, 0 `label`, 0 response).
    - `train_labels_diagnostic.jsonl` (`sha256: e0b40ed6...`): **344** nhãn `train` / **335** nhóm (`0: 186 / 1: 154 / 2: 3 / 3: 1`, **0 `val`**, **0 `test`**).
    - `bundle_manifest.json` (`sha256: a7e62253...`, `allow_nan=False`, `diagnostic_only=true`, `val_labels_present=0`, `test_labels_present=0`).
- **2 Notebook Kaggle GPU (nbformat 4.5 hợp lệ, kiểm AST toàn bộ code cells, chưa chạy cục bộ):**
  - `notebooks/kaggle_encode_bge_m3.ipynb` (`sha256: 85debaa8...`): encode toàn bộ 2.995 câu với `BAAI/bge-m3` (+ tùy chọn `intfloat/multilingual-e5-base`), xuất `emb_bge-m3.npy` + `emb_bge-m3_ids.json` tương thích 100% với `EmbeddingRouter.load_embedding_cache`.
  - `notebooks/kaggle_train_phobert_template.ipynb` (`sha256: 2b054151...`): khung huấn luyện `vinai/phobert-base-v2` (3 đầu nhị phân, `GroupKFold`, `SEED=42`), có guard `SMOKE_TEST=True` chặn chạy train bản chốt nếu `val_count == 0`.

---

## 2. Kiểm chứng

- **Pytest kết hợp (7 suites):** **161/161 PASS (4,61s)** (`test_prepare_kaggle_bundle`, `test_collection_local_recovery`, `test_collection_extended_supervise`, `test_tfidf_router`, `test_embed_router`, `test_eval_plots`, `test_worker_orchestrator`).
- **`git diff --check`:** PASS (0 lỗi whitespace/EOF).
- **`python3 -m scripts.check_agents`:** PASS (`agents=8`, `concurrency=3`).
- **`verify_bundle` trên `kaggle-bundle-v1`:** PASS (`verified: true`, `val_labels_present: 0`, `test_labels_present: 0`).

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:**
  - `defer_chunk37_host.sh` cần người dùng chạy 1 lần trên terminal host (Snap chặn `journalctl`) trước khi nối tiếp chunk 38+.
  - Hai notebook Kaggle chưa chạy thực tế trên GPU; chưa có `emb_bge-m3.npy`; train PhoBERT bản chốt vẫn chờ đủ nhãn `train`/`val`.
- **Bước tiếp theo:**
  1. Chạy `bash data/processed/audits/2026-12-10/label-recovery-and-status/defer_chunk37_host.sh` trên host rồi khởi chạy tiếp `LABEL-01` chunk 38+ (còn hạn `free-plan-20261210.json` đến `08:35+07` ngày 11/12).
  2. Upload `data/processed/audits/2026-12-10/kaggle-bundle-v1/` thành Kaggle Dataset (private) và chạy `notebooks/kaggle_encode_bge_m3.ipynb` trên GPU để lấy `emb_bge-m3.npy` cho R3.
  3. Chỉ commit/push/merge khi người dùng yêu cầu.
