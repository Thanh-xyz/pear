# Triển khai & đánh giá `ROUTER-02/R2-TFIDF-DEVELOPMENT` (scoped train344)

- **Run ID:** `093416-658707-r2-tfidf-development-train344`
- **Ngày (VN):** 2026-12-10 (`Asia/Ho_Chi_Minh`)
- **Trạng thái phạm vi:** **DONE scoped train344 diagnostic** (QA độc lập **PASS**, 0 CRITICAL/HIGH/MEDIUM; chưa tune `val`/heldout)
- **Liên kết chung:** [Plan](../../templates/plans/r2-tfidf-development.md) · [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md) · [Tuần 3](../../templates/weeks/week03.md)

## 1. Phạm vi & Đầu vào đã pin

- **Protocol đóng băng trước khi fit:** [docs/templates/plans/r2-tfidf-development.md](../../templates/plans/r2-tfidf-development.md).
- **Dữ liệu đầu vào (train-only, 0 val/test):**
  - `labels.jsonl`: `data/responses/resumable-labels-v1/snapshots/be6cecaa17f440ca862282d0bcea1e0d/labels.jsonl` (`sha256: 2c75dc8a2f91674c7d144a846bfab64097fa3b8e86667ecc8cd3d23201217e5b`)
  - `dataset.jsonl` V2: `data/processed/versions/150506-226498-data-registry-v2/dataset.jsonl` (`sha256: 4fc89fd8af686239079451c14ae3f2cf616a4b06ce4c315f465ee1ca5dfe7128`)
- **Phạm vi thực tế:** **344 dòng `train` `assigned` / 335 `group_id`** (`math_vi: 72`, `vigsm8k: 89`, `vimathqa: 100`, `vnhsge: 83`); `val_rows_loaded = 0`, `test_rows_loaded = 0`.
- **Kiến trúc R2:** `TfidfRouter` (`src/routers/tfidf.py`) kết hợp `TfidfVectorizer(word, 1–2 gram)` + `TfidfVectorizer(char_wb, 2–5 gram)` + 3 bộ `LogisticRegression` nhị phân độc lập theo từng tầng (`C=1.0`, `class_weight=None`, `random_state=42`, ngưỡng mặc định `tau=0.5`, xử lý an toàn fold đơn lớp, hỗ trợ `joblib` `save`/`load`).

## 2. Kết quả 5-fold GroupKFold OOF trên 344 train IDs

| Policy | Đúng / 344 | Accuracy | Modeled Total Cost (USD) | Modeled Mean Cost (USD) | Phân bố gọi Local / Flash / Pro |
|---|---:|---:|---:|---:|---|
| `B0_local` | 186 / 344 | 54,07% | $0,00000000 | $0,00000000 | 344 / 0 / 0 (100% / 0% / 0%) |
| `B1_flash` | 338 / 344 | 98,26% | $0,06737790 | $0,00019587 | 0 / 344 / 0 (0% / 100% / 0%) |
| `B2_pro` | 340 / 344 | 98,84% | $0,13936438 | $0,00040513 | 0 / 0 / 344 (0% / 0% / 100%) |
| `R1_tree_group_oof_tau_0.5` | 241 / 344 | 70,06% | $0,02767853 | $0,00008046 | 227 / 116 / 1 (66,0% / 33,7% / 0,3%) |
| **`R2_tfidf_group_oof_tau_0.5`** | **256 / 344** | **74,42%** | **$0,02974982** | **$0,00008648** | **215 / 129 / 0 (62,5% / 37,5% / 0%)** |

- **Per-tier OOF ROC-AUC (R2 vs R1-tree):**
  - **Local** (`186` đúng / `158` sai): R2 = **`0,6343`** (Brier `0,2361`) vs R1-tree = `0,5757` (Brier `0,2787`).
  - **Flash** (`338` đúng / `6` sai — mất cân bằng mạnh): R2 = `0,3368`.
  - **Pro** (`340` đúng / `4` sai — mất cân bằng mạnh): R2 = `0,6140`.
- **Độ trễ điều phối đơn câu (CPU, đo trên model fit toàn 344 câu train):** `mean = 1,63 ms`, `p50 = 1,50 ms`, `p95 = 2,03 ms`.
- **Artifact:** `data/processed/audits/2026-12-10/r2-tfidf-train344/{audit.json,oof_predictions.csv,threshold_sweep.csv}`.

## 3. Kiểm chứng & QA độc lập

- **Pytest (Coordinator):** `141 passed in 2.68s` gồm `tests/test_tfidf_router.py` (35), `test_tree_router.py`, `test_rule_router.py`, `test_worker_orchestrator.py`, `test_collection_extended_supervise.py`, `test_collection_local_recovery.py`.
- **Independent Read-only QA (`research` subagent):** **PASS** (0 CRITICAL / 0 HIGH / 0 MEDIUM; 3 ghi nhận LOW về test invariance/R1 CSV probability columns/CLI smoke test). Đã đối chiếu độc lập 0 rò rỉ `val`/`test`, 0 `group_id` cắt ngang 5 fold, 0 rò rỉ TF-IDF trong CV, và parity số học tuyệt đối (`<= 1e-14`) giữa `audit.json`, `oof_predictions.csv` và `threshold_sweep.csv` (19 mốc ngưỡng).

## 4. Giới hạn & Bước tiếp theo

- Đây là kết quả **train-only diagnostic** trên 344/2.008 train IDs; chưa tune `C`/`class_weight` trên `val`, chưa tách từ tiếng Việt (`underthesea`/`pyvi`), chưa so sánh bản đa lớp (a), và chưa có điểm heldout `val`/`test`. Chi phí là modeled non-billed, chi phí thực/hardware vẫn `unknown`.
- **Bước tiếp theo:** (1) bổ sung R2 tách từ tiếng Việt + so sánh đa lớp (a) hoặc triển khai khung `src/routers/embed.py` (R3) & `eval/plots.py` (Pareto v1); (2) song song gỡ chặn local `http_500` ở chunk 36 để tiếp tục thu nhãn `LABEL-01` hướng tới đủ train/val/test.
