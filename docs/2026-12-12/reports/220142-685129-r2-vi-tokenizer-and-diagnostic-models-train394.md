# Báo cáo đợt thực hiện: Tách từ tiếng Việt (`pyvi`) cho `R2 TF-IDF`, xuất `models/*.joblib` (`train394`) & nối tiếp `LABEL-01` (chunk 46+)

- **Run:** `220142-685129-r2-vi-tokenizer-and-diagnostic-models-train394`
- **Ngày giờ (VN):** `2026-12-12 22:01:42+07:00`
- **Nhánh Git (local):** `main` (chưa commit/push/merge)
- **Phạm vi:**
  1. **Ý 1 (`LABEL-01` chunk 46+):** tạo `free-plan-20261212.json` theo xác nhận Groq Billing (`Personal / Default Project`, `Free $0 Current Plan`) của người dùng ngày 12/12/2026, tái dùng `op-proof-chunk41.json` (`sha256: 6495d754...`), khởi chạy vòng lặp thu nhãn liên tục ở nền (8 IDs/chunk, dừng sạch khi gặp guard/quota).
  2. **Ý 3a (`ROUTER-02/R2-VI-TOKENIZER-EXPERIMENT`):** cài `pyvi` (`0.1.1`) + `sklearn-crfsuite` (`0.5.0`), mở rộng `TfidfRouter` (`src/routers/tfidf.py`) thêm `word_tokenizer: str | None = None` (`None` / `"pyvi"`) picklable và tương thích ngược 100%, bổ sung unit tests (`tests/test_tfidf_router.py`), chạy benchmark 5-fold `GroupKFold` OOF (`scripts/compare_r2_vi_tokenizer.py`) trên **394 nhãn `train` / 384 nhóm** (`0d75f4a2...`, 0 `val`/`test`, 0 rò rỉ nhóm).
  3. **Ý 3b (`ROUTER-03/DIAGNOSTIC-MODEL-EXPORT`):** thêm `models/` vào `.gitignore`, viết `scripts/export_diagnostic_models.py` + `tests/test_export_diagnostic_models.py`, huấn luyện và xuất 5 file `.joblib` chẩn đoán trên 394 nhãn `train` kèm `models/manifest.json` và xác minh roundtrip `predict_proba` + `route(tau=0.5)` khớp tuyệt đối (`atol=1e-12`).

---

## 1. Kết quả đã xác minh

### 1.1. Tách từ tiếng Việt `pyvi` cho R2 TF-IDF (`n=394 train / 384 groups`, `diagnostic_only=true`, `modeled_non_billed` USD)

*(Baselines trên `n=394`: `B0_local 53,81% ($0)`, `B1_flash 97,72% ($0,0761)`, `B2_pro 98,98% ($0,1581)`, `Oracle 99,75% ($0,0459)`.)*

| Router | Word vocab (có `_`) | Local AUC | Flash AUC | Pro AUC | Acc @ $\tau=0,5$ | APGR | CPT-50 | CPT-80 | Acc @ 30% B2 | CPU p50 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `R2_tfidf_binary_raw` | 8.429 (161) | **0,6785** | 0,3261 | 0,6179 | 77,92% (307) | **0,7646** | 0,2228 | 0,4176 | 82,23% | **1,83** |
| `R2_tfidf_binary_pyvi` | 8.449 (2.781) | 0,6709 | 0,3218 | **0,6385** | 76,90% (303) | 0,7634 | **0,2193** | 0,4251 | **83,25%** | 2,68 |
| `R2_tfidf_multiclass_raw` | 8.429 (161) | 0,6776 | **0,4165** | 0,5266 | **79,44%** (313) | 0,7625 | 0,2375 | 0,3901 | 81,73% | 4,50 |
| `R2_tfidf_multiclass_pyvi` | 8.449 (2.781) | 0,6711 | 0,4066 | 0,5333 | 78,17% (308) | 0,7626 | 0,2263 | **0,3849** | 82,23% | 3,21 |

- **Kết luận:** Vì `TfidfRouter` đã kết hợp `char_wb` (2–5 gram) song song với `word` (1–2 gram), tách từ `pyvi` (tăng token ghép có `_` từ `161 → 2.781`) hầu như giữ nguyên `APGR` (`-0,0013` binary / `+0,0001` multiclass), cải thiện nhẹ `Acc@30%B2` (`+1,02 pp` binary, `+0,51 pp` multiclass) và `CPT-50` (`-0,0035` / `-0,0112`) với phụ trội CPU chỉ `~0,84 ms`. Giữ mặc định `word_tokenizer=None` (không phụ thuộc ngoài, Local AUC & APGR cao nhất) và giữ `word_tokenizer="pyvi"` như tùy chọn ablation.
- **Artifact (`data/processed/audits/2026-12-12/r2-vi-tokenizer-train394/`):**
  - `comparison.json` (`allow_nan=False`), `summary_table.csv` (`sha256: 2a641e5c...`), `cost_accuracy_vi_tokenizer.png` (`sha256: 37014811...`).

### 1.2. Xuất `models/*.joblib` chẩn đoán (`n=394 train / 384 groups`, `0 val/test`, gitignored)

| Artifact | Family | Size | SHA-256 (prefix) | Roundtrip 10 mẫu |
|---|---|---:|---|---|
| `models/tfidf.joblib` | R2 (`binary`, raw) | 1,35 MB | `517e9bfe...` | PASS (`atol=1e-12`) |
| `models/tfidf_pyvi.joblib` | R2 (`binary`, `pyvi`) | 1,36 MB | `3a9e140c...` | PASS (`atol=1e-12`) |
| `models/embed_logreg.joblib` | R3 (`logreg`) | 26,4 KB | `a10e2e24...` | PASS (`atol=1e-12`) |
| `models/embed_mlp_sigmoid.joblib` | R3 (`mlp`, `sigmoid`) | 37,9 MB | `6e5565e7...` | PASS (`atol=1e-12`) |
| `models/embed_knn20.joblib` | R3 (`knn`, `k=20`) | 9,69 MB | `1b8ccc4f...` | PASS (`atol=1e-12`) |

- Manifest tổng hợp tại `models/manifest.json` (`all_roundtrip_parity_ok=true`, `val_rows_loaded=0`, `test_rows_loaded=0`).

### 1.3. Nối tiếp `LABEL-01` (chunks 46–48 hoàn tất/dừng fail-closed sạch)

- **Chunks 46–47 (`rc=0`, `565,6s` & `475,0s`, `0 lỗi`):** chạy sạch, tăng tổng nhãn `394 → 400` sau chunk 46 và tiếp tục sang chunk 48.
- **Chunk 48 (`rc=2`, `415,9s`, `worker_reaped=true`, `STOPPED_BLOCKED`):** tổng đạt **413 / 2.995 nhãn** (+68 responses / +19 nhãn trong cả đợt chunks 46–48; `0: 220 / 1: 187 / 2: 5 / 3: 1`, `2.582 unknown`), `1.207` complete / `1` `blocked` / `1` `deferred_local_http_500` / `7.566` pending, `100 findings`, `manual_blocked: true`, snapshot `424a3b3d...`, `label_sha256: 2e49d798...`.
- **Nguyên nhân dừng:** `math-counting_and_probability-539/pro` (`attempt 020081d02a60416b878e81d4f0326976`, `http_id=2077`) lỗi transport ở bước `metadata` GET trước generation (**0 POST** đã gửi cho attempt này, `output_tokens=0`, `cost_usd=0.0`). Có thể gỡ sạch bằng audited `unsent-reconciliation` (`propose-unsent` → `apply`) rồi tiếp tục chunk 49 trong khung `free-plan-20261212.json` (hạn `21:50+07` ngày 13/12/2026).

---

## 2. Kiểm chứng

- **Pytest (5 suites):** **173/173 PASS (10,05s)** (`test_tfidf_router.py`, `test_embed_router.py`, `test_export_diagnostic_models.py`, `test_prepare_kaggle_bundle.py`, `test_collection_local_recovery.py`).
- **Independent QA Reviewer (read-only subagent):** **PASS** (0 CRITICAL / 0 HIGH / 0 MEDIUM / 2 LOW; đã dọn 2 import thừa `LOW-1`).
- **`scripts.check_agents`:** PASS (`agents=8`, `concurrency=3`); **`git diff --check`:** PASS; `git check-ignore models/` PASS.
- **Lưu ý vận hành worker:** external `codex_exec` worker (`scripts/run_worker.py`) gặp lỗi thiếu binary `/home/thanh/snap/antigravity-cli/common/local/bin/codex-code-mode-host`, nên Coordinator đã thực thi trực tiếp và dùng subagent read-only cho QA độc lập.

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:** Benchmark `pyvi` và 5 file `models/*.joblib` đều là chẩn đoán trên **394 nhãn `train`** (`0 val/test`, `modeled_non_billed`), chưa phải đánh giá heldout hay model cuối sau tune `val`; chưa thử `underthesea` trên Python 3.14.
- **Bước tiếp theo:** Tiếp tục để `LABEL-01` chunk 47+ chạy nền tới khi người dùng yêu cầu dừng hoặc gặp guard/quota; sẵn sàng đóng gói/push PR #13 khi người dùng yêu cầu.
