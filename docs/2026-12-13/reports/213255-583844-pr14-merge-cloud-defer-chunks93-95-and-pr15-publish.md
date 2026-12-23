# Báo cáo bàn giao — Merge PR #14, Audited Cloud Defer, `LABEL-01` Chunks 93–95 (`698/2.995` nhãn) & Mở PR #15

- **Thời gian hoàn tất:** 2026-12-13 21:33 (`Asia/Ho_Chi_Minh`)
- **Trạng thái Git & GitHub:**
  - **PR #14 MERGED** vào `main` (`https://github.com/Thanh-xyz/pear/pull/14`, merge commit `09586f913ccce563176cf9a685feda4d2be0818e`, exact head guard `6cedb60`).
  - **Nhánh đóng gói PR #15:** `feat/week8-offline-prep-and-chunks-67` (tách từ `6cedb60`, sẽ push & mở PR #15 ngay sau khi kiểm tra secret/diff/link/readback đạt 100%).
- **Trạng thái đợt:**
  - **Audited Cloud Defer (`src/collection_cloud_defer.py`, `scripts/defer_cloud_uncertain.py`, `tests/test_collection_cloud_defer.py`):** DONE (`3/3` tests PASS; tổng **415/415 targeted pytest PASS** trên 19 suites). Đã áp dụng hash-bound `defer-chunk92-b39540d4.json` (`sha256: 27dee1c8...`) chuyển đúng 1 slot `math-intermediate_algebra-517/flash` sang `deferred_cloud_uncertain_transport` (`slot_requeued=false`, `reservations_refunded=false`, giữ nguyên mọi counters và frozen pins).
  - **`LABEL-01` chunks 93–95:** **DONE sạch (`3/3 rc=0`, `698/2.995` nhãn, `2.251` complete, `manual_blocked: false`, 0 task nền)** — dừng sạch lúc `21:32+07`, cách mốc hết hạn `21:50+07` của `free-plan-20261212.json` 17 phút an toàn.

---

## 1. Kết quả `LABEL-01` Chunks 93–95 (thực chạy sau audited defer)

Pin áp dụng:
- Job canonical: `data/responses/resumable-labels-v1`
- Audited defer chunk 92: `data/processed/audits/2026-12-13/label-collection-continuous/defer-chunk92-b39540d4.json` (`sha256: 27dee1c8334c922abe7257f1e157c4bd8bd2453424af4e43f21926ef09e98ab8`, `APPLIED_DEFERRED_NO_REQUEUE`)
- Free evidence: `data/processed/audits/2026-12-12/label-collection-continuous/free-plan-20261212.json` (`sha256: 7d62fa20...`, hết hạn `2026-12-13T21:50:00+07:00`)
- Operational proof: `data/processed/audits/2026-12-13/label-collection-continuous/op-proof-chunk55.json` (`sha256: b08a4f8b...`, giữ nguyên 0 drift)

| Chunk | Session | RC | Thời gian | Complete | Nhãn tích lũy | Phân bố `0/1/2/3` | Findings | HTTP | Snapshot |
|---|---|---:|---:|---:|---:|---|---:|---:|---|
| 93 | `15f33368...` | 0 | 432,9s | 2.203 | 682 / 2.995 | `367 / 306 / 7 / 2` | 181 | 3.787 | `cccfc56e...` |
| 94 | `00828c3f...` | 0 | 452,5s | 2.227 | 690 / 2.995 | `370 / 311 / 7 / 2` | 181 | 3.828 | `31d347c9...` |
| 95 | `96e9b2b4...` | 0 | 453,8s | **2.251** | **698 / 2.995** | **`372 / 316 / 7 / 3`** | 181 | **3.869** | `6f65bb07...` |

- **Tăng ròng đợt này:** `+70` responses (`2.181 → 2.251`), `+20` nhãn (`678 → 698`, chunks 94 & 95 đạt `8/8` nhãn mới và `0` finding mới), `0` manual block, `worker_reaped = true`.
- **Tổng cả ngày 13/12/2026:** từ chunk 51 → chunk 95, nhãn tăng **`419 → 698 / 2.995`** (`+279` nhãn `train`).
- **Trạng thái job sau chunk 95:**
  - `assigned_rows`: **698 / 2.995** (`698 train`, `0 val`, `0 test`; `unknown_rows`: **2.297**).
  - `slot_counts`: `2.251 complete` / `1 deferred_local_http_500` / `1 deferred_cloud_uncertain_transport` / `6.522 pending`.
  - `counters`: `http = 3.869 / 18.110`, `generation_attempts = 2.258 / 8.805`, `aux_http = 104 / 500`, `output_tokens_reserved = 7.695.360 / 30.136.320`, `modeled_cost_reserved_usd = 53,32412416 / 209,12` (ước tính mô phỏng `modeled_non_billed`; billed/hardware `unknown`).
  - Snapshot cuối: `data/responses/resumable-labels-v1/snapshots/6f65bb07cb0d4945bbb6353f590e79d8` (`label_sha256: 43e2fee2485f62385701f7ae1c8c91af8edb67f133db1c89b2484200c0129a6e`, `manifest_sha256: 1d1b3769917661c6b01da8d32a7bb276122ee5f1fbd496fb336b4fbd3a84853e`).
  - Artifact CLI logs: `data/processed/audits/2026-12-13/label-collection-continuous/chunk-09{3,4,5}-cli.json`.

---

## 2. Cơ chế Audited Cloud Defer & Đóng gói Git/PR

1. **Extension append-only `src/collection_cloud_defer.py` + `scripts/defer_cloud_uncertain.py`:**
   - Không chỉnh sửa bất kỳ file nào nằm trong `runtime_pins` hay `extension_pins` của `op-proof-chunk55.json`.
   - Quy trình 2 bước ràng buộc SHA-256 (`propose` → `apply`), **chỉ defer không bao giờ requeue**, bảo toàn nguyên vẹn `attempts`/`http`/`meta`/`stopped_chunks` và toàn bộ counters đặt chỗ, giữ nguyên nhãn câu tương ứng là `unknown`.
2. **Git / PR #14 & PR #15:**
   - **PR #14** đã được merge vào `main` (`09586f9`).
   - Toàn bộ sản phẩm Tuần 8 offline prep (`report/draft.md`, `report/slides_outline.md`, `scripts/check_repo_readiness.py`, `README.md`), bộ điều phối held-out (`scripts/run_heldout_eval.py`), 2 notebook Clean Run All (`notebooks/03_error_analysis.ipynb`, `notebooks/04_ablation.ipynb`), audited cloud defer (`src/collection_cloud_defer.py`, `scripts/defer_cloud_uncertain.py`) và chuỗi báo cáo chunks 67–95 được đóng gói vào **PR #15** (sau khi quét secret `0` hit và kiểm `git diff --check` PASS).

---

## 3. Kiểm chứng & giới hạn

- **Targeted pytest (19 suites):** **415 passed in 8.29s** (0 gọi LLM API thật, 0 dữ liệu `val`/`test`).
- **Repo readiness & Docs:** `check_repo_readiness --json` **`PASS`** (`0` secret finding); `git diff --check` PASS; `tests/test_documentation_layout.py` **16/17 PASS** (0 link hỏng trong `README.md`, `docs/**/*.md` và 2 notebook mới; chỉ còn 1 link cũ 08/12 có sẵn trong `notebooks/48_continuous_full_labels.ipynb`).
- **Task nền:** `0` background task đang chạy.
- **Giới hạn:** `free-plan-20261212.json` hết hạn lúc `21:50+07` ngày 13/12/2026 — cần làm mới Free-plan evidence trước khi chạy tiếp từ **chunk 96**; toàn bộ đánh giá `val`/`test`, trọng số PhoBERT Kaggle, review tay 30/20 câu, video demo và PDF báo cáo hoàn chỉnh vẫn ở trạng thái `TODO`.
