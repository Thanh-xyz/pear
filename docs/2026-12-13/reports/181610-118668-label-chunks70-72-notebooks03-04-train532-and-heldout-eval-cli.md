# Báo cáo bàn giao — `LABEL-01` Chunks 70–72 (`550/2.995` nhãn), Notebooks `03_error_analysis.ipynb` & `04_ablation.ipynb` (`train532` diagnostic) và `scripts/run_heldout_eval.py`

- **Thời gian hoàn tất:** 2026-12-13 18:16 (`Asia/Ho_Chi_Minh`)
- **Nhánh Git (chỉ local):** `feat/week8-offline-prep-and-chunks-67` (tách từ PR #14 `6cedb60`; chưa commit/push/merge)
- **Trạng thái đợt:**
  - `LABEL-01` chunks 70–72: **DONE sạch (`3/3 rc=0`, `550/2.995` nhãn, `manual_blocked: false`, 0 task nền)**
  - `scripts/run_heldout_eval.py` + `tests/test_heldout_eval.py`: **DONE offline** (`7/7` tests PASS; kiểm chứng fail-closed `exit 2` trên snapshot thật `train532` / `0 val` / `0 test`).
  - `notebooks/03_error_analysis.ipynb` & `notebooks/04_ablation.ipynb`: **DONE trong phạm vi chẩn đoán `train532`** (`0 val/test`, Clean Run All `0` lỗi từ kernel sạch, kiểm tra trực quan cả `6/6` PNG nội tuyến).
  - Toàn bộ kiểm thử mục tiêu (18 suites): **409/409 PASS trong 8,12s**; `check_repo_readiness --json` **`PASS`** (`489` file tracked, `0` secret finding).
  - Nghiệm thu thực tế trên `val`/`test`, trọng số PhoBERT Kaggle, review tay 30/20 câu và xuất PDF báo cáo: **CHƯA LÀM (TODO)**.

---

## 1. Kết quả `LABEL-01` Chunks 70–72 (thực chạy)

Pin áp dụng cho cả 3 chunk:
- Job canonical: `data/responses/resumable-labels-v1`
- Free evidence: `data/processed/audits/2026-12-12/label-collection-continuous/free-plan-20261212.json` (`sha256: 7d62fa20ddcd782183f58125f219d3d5b847474b967d10cb12fa72d8fbea483b`, hiệu lực tới `2026-12-13T21:50:00+07:00`)
- Operational proof: `data/processed/audits/2026-12-13/label-collection-continuous/op-proof-chunk55.json` (`sha256: b08a4f8b3cb007c95cc2309de1e6947918bb87a31ef678f9f9db243459772a45`)

| Chunk | Session | RC | Thời gian | Complete | Nhãn tích lũy | Phân bố `0/1/2/3` | Findings | HTTP | Snapshot |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 70 | `33cb266f...` | 0 | 441,3s | 1.673 | **537 / 2.995** | `289 / 241 / 6 / 1` | 139 | 2.879 | `409810b1...` |
| 71 | `6a3af874...` | 0 | 459,8s | 1.697 | **543 / 2.995** | `292 / 244 / 6 / 1` | 141 | 2.920 | `9907a867...` |
| 72 | `a8253add...` | 0 | 452,1s | 1.721 | **550 / 2.995** | `296 / 247 / 6 / 1` | 143 | 2.961 | `a666acbd...` |

- **Tăng ròng đợt này:** `+72` responses (`1.649 → 1.721`), `+18` nhãn (`532 → 550`), `0` manual block, `worker_reaped = true`, `automatic_restart = false`.
- **Trạng thái job sau chunk 72:**
  - `assigned_rows`: **550 / 2.995** (toàn bộ thuộc `train`, `0 val`, `0 test`; `unknown_rows`: **2.445**).
  - `slot_counts`: `1.721 complete` / `1 deferred_local_http_500` / `7.053 pending`.
  - `counters`: `http = 2.961 / 18.110`, `generation_attempts = 1.727 / 8.805`, `aux_http = 81 / 500`, `output_tokens_reserved = 5.882.880 / 30.136.320`, `modeled_cost_reserved_usd = 40,75638784 / 209,12` (ước tính mô phỏng trên bảng giá công khai, không phải hóa đơn; billed/hardware vẫn `unknown`).
  - Snapshot cuối: `data/responses/resumable-labels-v1/snapshots/a666acbdef2a4636be594b4d9aaad453` (`label_sha256: af27d2ec6934ac308fbaa30eed793de8386341c20c56d4b384834792b2a50a6b`, `manifest_sha256: c18e254f799a4f162a8849bccc538c400bec104642432e68449f8e5b46af6003`).
  - Artifact CLI logs: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-07{0,1,2}-cli.json`.

---

## 2. Kết quả hạ tầng Held-Out & 2 Notebook Tuần 7 (Chẩn đoán `train532`, `0 val/test`)

### 2.1. Bộ điều phối đánh giá Held-Out (`scripts/run_heldout_eval.py`, `tests/test_heldout_eval.py`)
- Triển khai 3 chế độ fail-closed: `--mode check` (read-only audit phủ nhãn 3 split, trả exit `2` khi `val`/`test` chưa phủ 100%), `--mode val` (fit trên `train`, chọn `tau*`, xuất `val_summary.csv` + `val_lock.json` kèm SHA-256), và `--mode test` (bắt buộc `--confirm-test-once` + `--val-lock-file` khớp `dataset_sha256` + từ chối ghi đè `test_summary.csv` để đảm bảo đánh giá `test` đúng 1 lần duy nhất).
- Chống rò rỉ `group_id` trước fit và bảo toàn chi phí thiếu (`None`, không ép `0`).
- **Kiểm chứng:** `7/7` unit & integration tests PASS (gồm kiểm chứng thực tế `--mode check` trên snapshot `fb66585b...` xác nhận `train=532`, `val=0`, `test=0`, `val_ready=false`, `test_ready=false`, exit `2`).

### 2.2. Notebook `notebooks/03_error_analysis.ipynb` (`train532` OOF diagnostic, `0 val/test`)
- **Clean Run All** từ kernel sạch (`OPENBLAS_NUM_THREADS=1`): **4 code cells / 0 lỗi**, dùng 100% logic dùng chung từ `eval/error_analysis.py` với `R2_tfidf_binary` 5-fold `GroupKFold` OOF (`seed=42`, `tau=0.5`, `532` dòng / `519` nhóm).
- **Kết quả chẩn đoán chính:**
  - `exact = 308 (57,89%)`, `under_route = 131 (24,62%)`, `over_route = 92 (17,29%)`, `unsolvable_label3 = 1 (0,19%)`, `unknown_excluded = 0`.
  - Chi phí lãng phí do over-route (`modeled_non_billed`): `$0.015944` (`0` unknown costs).
  - Phi đơn điệu trên `train532`: `local_ok_pro_wrong = 2/532 (0,38%)`, `local_ok_flash_wrong = 3/532 (0,56%)`, `flash_ok_pro_wrong = 1/532 (0,19%)`.
  - Trích mẫu `30` under-route + `20` over-route (`review_status="not_reviewed"`, lưu tại `data/processed/audits/2026-12-13/nb03-error-analysis-train532/error_review_sample_not_reviewed.jsonl`) và xuất/kiểm tra trực quan 2 PNG (`confusion_matrix.png`, `error_rates_by_source.png`).

### 2.3. Notebook `notebooks/04_ablation.ipynb` (`train532` diagnostic, `0 val/test`)
- **Clean Run All** từ kernel sạch (`OPENBLAS_NUM_THREADS=1`): **4 code cells / 0 lỗi**, dùng 100% logic dùng chung từ `eval/ablation.py`, chia nhóm nội bộ `inner_train=400 (389 nhóm)` / `inner_eval=132 (130 nhóm)` (`0` giao nhóm, `seed=42`).
- **Kết quả chẩn đoán chính (5 ablations):**
  1. **Train-size learning curve (`R2_tfidf_binary`):** `local_auc` tăng đơn điệu `0,5700 (10%) → 0,5852 (25%) → 0,6445 (50%) → 0,6829 (100%)`, `APGR` tăng `0,7174 → 0,7335`, `CPT-80` giảm `0,4815 → 0,4218`.
  2. **Feature/variant ablation:** `manual_22_features_tree` (`local_auc=0,5503`, `APGR=0,6976`) vs `tfidf_binary` (`local_auc=0,6829`, `APGR=0,7335`) vs `tfidf_multiclass` (`local_auc=0,6799`, `APGR=0,7322`).
  3. **2 tầng vs 3 tầng:** tại `tau=0.5`, 3 tầng tiết kiệm **51,04%** chi phí mô phỏng so với 2 tầng (`$0.011758` vs `$0.024013`); tại `tau=0.7` đạt `96,21%` accuracy (so với `96,97%` của 2 tầng) và tiết kiệm `2,49%`.
  4. **LOSO trên cả 4 nguồn (`0` overlap dropped):** `math_vi` (`APGR=0,7616`), `vnhsge` (`0,7403`), `vigsm8k` (`0,7376`), `vimathqa` (`0,7182`).
  5. **Độ nhạy giá Pro (`target_accuracy_ratio=0.95`):** `1.0×` → `tau*=0.65` (`47,78%` B2 cost); `0.5×` → `tau*=0.65` (`95,55%`); `0.25×` → `tau*=1.00` (chuyển sang `100% Pro`).
- Xuất 5 bảng CSV + kiểm tra trực quan cả 4 PNG (`train_size`, `tier_count`, `loso`, `price_sensitivity`) trong `data/processed/audits/2026-12-13/nb04-ablation-train532/`.

---

## 3. Kiểm chứng, ghi nhận worker & giới hạn

- **Targeted pytest (18 suites):** **409 passed in 8.12s** (0 gọi LLM API thật, 0 dữ liệu `val`/`test`).
- **Repo readiness & Docs:** `python -m scripts.check_repo_readiness --json` **`PASS`** (`489` file tracked, `0` secret finding); `git diff --check` PASS; `tests/test_documentation_layout.py` **16/17 PASS** (0 link hỏng trong `README.md`, `docs/**/*.md` và 2 notebook mới; chỉ còn 1 link cũ 08/12 có sẵn trong `notebooks/48_continuous_full_labels.ipynb`).
- **Ghi nhận điều phối worker:** 3 worker `W8-HELDOUT-EVAL-CLI`, `W7-NB-ERROR-ANALYSIS`, `W7-NB-ABLATION` chạm timeout `480s` do endpoint `api.xingchiapi.com` chậm phản hồi catalog; Coordinator đã trực tiếp hoàn thiện, chạy Clean Run All từ kernel sạch và kiểm chứng toàn bộ 6 PNG cùng 409/409 tests.
- **Giới hạn:** toàn bộ số liệu trong `03_error_analysis.ipynb` và `04_ablation.ipynb` là chẩn đoán trên `train532` (`0 val/test`), chưa phải kết luận held-out; còn `1.458 train` / `493 val` / `494 test` chưa phủ nhãn.

---

## 4. Bước tiếp theo

1. Tiếp tục chạy `LABEL-01` từ **chunk 73** trước `21:50+07` hôm nay (`manual_blocked: false`, còn ~3,5 tiếng hiệu lực của `free-plan-20261212.json`).
2. Review/merge **PR #14** (`https://github.com/Thanh-xyz/pear/pull/14`) rồi đóng gói nhánh `feat/week8-offline-prep-and-chunks-67` (gồm Tuần 8 + Notebooks 03–04 + `run_heldout_eval.py`) thành PR mới khi người dùng yêu cầu.
3. Khi phủ đủ nhãn `val`/`test`, chạy `scripts/run_heldout_eval.py --mode val` → khóa cấu hình → huấn luyện PhoBERT Kaggle → chạy `--mode test --confirm-test-once` đúng 1 lần để điền các mốc `[PENDING_VAL_RESULT]` / `[PENDING_TEST_RESULT]`.
