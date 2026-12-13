# Báo cáo đợt thực hiện: Đóng gói PR #13, Triển khai R6 (Cascade) & R7 (Cost-Aware) chẩn đoán trên `train438`, và Checkpoint `LABEL-01` chunk 54

- **Run:** `135650-895960-pr13-r6-r7-diagnostic-train438-and-chunk54-block`
- **Ngày giờ (VN):** `2026-12-13 13:56:50+07:00`
- **Nhánh Git (local):** `feat/r6-r7-offline-and-chunks-54` (tách từ PR #13 `a841f0d`)
- **Phạm vi:**
  1. **GIT / PR #13:** đóng gói, quét secret (36 files / 0 hit), push nhánh `feat/r2-r3-vi-tokenizer-calibration-eda-and-chunks-53` và tạo **PR #13** (`https://github.com/Thanh-xyz/pear/pull/13`).
  2. **`ROUTER-06-07` (R6 Cascade + R7 Cost-Aware Thresholding, offline chẩn đoán trên `train438`, `0 val/test`):** viết `src/routers/cascade.py`, `src/routers/threshold.py`, `tests/test_cascade_router.py`, `tests/test_threshold_router.py`, `scripts/audit_r6_r7_diagnostic.py`, bổ sung `docs/templates/notes/methods.md`, và chạy 5-fold GroupKFold OOF trên **438 nhãn `train`** (`a26e9eaf...`, `0 val/test`, `diagnostic_only=true`, `modeled_non_billed`).
  3. **`LABEL-01` chunk 54:** chạy tiếp sau PR #13, đạt **439/2.995 nhãn** rồi dừng fail-closed (`rc=2`, `manual_blocked: true`) do local Ollama timeout khi chạy song song CPU với MLP.

---

## 1. Kết quả đã xác minh

### 1.1. PR #13
- **URL:** `https://github.com/Thanh-xyz/pear/pull/13` · **Head commit:** `a841f0d` · **36 files** · **Secret scan:** 0 hit.

### 1.2. Benchmark chẩn đoán R2, R3, R6, R7 vs B3 ngẫu nhiên (`train438` OOF, `0 val/test`, `modeled_non_billed` USD)

| Router | APGR | Vượt B3 (`0,5000`) | CPT-50 | CPT-80 | Acc @ 30% B2 | Min cost @ 95% B2 | Mean latency @ $\tau=0,5$ (s) |
|---|---:|:---:|---:|---:|---:|---:|---:|
| `R3_bge_knn20` | **0,7764** | True | **0,2174** | 0,4000 | **84,47%** | 45,18% B2 | 22,14 |
| `R7_cost_aware_r2` | 0,7630 | True | 0,2519 | **0,3887** | 82,88% | 44,03% B2 | 43,19 |
| `R2_tfidf_binary` | 0,7623 | True | 0,2827 | 0,4093 | 83,33% | 44,35% B2 | 23,89 |
| `R7_cost_aware_r3mlp` | 0,7582 | True | 0,2535 | 0,3917 | 83,56% | 45,11% B2 | 44,40 |
| `R6_cascade_hybrid_r3mlp` | 0,7552 | True | 0,2647 | 0,4313 | 79,22% | **43,13% B2** | 23,93 |
| `R6_cascade_pure_r3mlp` | 0,7552 | True | 0,2647 | 0,4313 | 79,22% | **43,13% B2** | 23,94 |
| `R3_bge_mlp_sigmoid` | 0,7551 | True | 0,2647 | 0,4313 | 79,22% | **43,13% B2** | **21,78** |

- **Nhận xét chính:**
  - **7/7 router vượt xa `B3` ngẫu nhiên** (`APGR = 0,5000`). `R3_bge_knn20` dẫn đầu `APGR (0,7764)`, `CPT-50 (0,2174)` và `Acc@30%B2 (84,47%)`.
  - **R7 Cost-Aware** cải thiện rõ rệt `CPT-80` trên cả R2 (`0,4093 → 0,3887`) lẫn R3-MLP (`0,4313 → 0,3917`) và nâng `Acc@30%B2` của R3-MLP thêm `+4,34 pp` (`79,22% → 83,56%`).
  - **R6 Cascade (RQ2)** giữ nguyên `APGR (0,7552)` nhưng chịu phụ trội độ trễ cộng dồn `+2,15 s` trung bình tại $\tau=0,5$ so với predictive routing (`23,93 s` vs `21,78 s`).
- **Artifacts (`data/processed/audits/2026-12-13/r6-r7-diagnostic-train438/`):** `r6_r7_diagnostic_summary.json`, `r6_r7_summary_table.csv`, 7 file `sweep_*.csv`, `pareto_r2_r3_r6_r7_train438.png`, `latency_r3_r6_r7_train438.png`.

### 1.3. `LABEL-01` chunk 54 (`STOPPED_BLOCKED` — `journalctl` permission trong snap)
- Chunk 54 (`297,7s`, `rc=2`, `worker_reaped=true`): thu thêm +6 responses / +1 nhãn → **439 / 2.995 nhãn** (`0: 237 / 1: 196 / 2: 5 / 3: 1`, `2.556 unknown`, `1.307` complete / `1` `uncertain` / `1` `deferred_local_http_500` / `7.466` pending, `110 findings`, snapshot `17be5c2a...`, `label_sha256: 12e1a54da98a...`).
- **Nguyên nhân dừng:** `vimathqa-vimathqa_train_v1-3754/local` (`attempt 273c614ad1d94614be22c5438c2dcb1d`, `state: uncertain`) chạm timeout local khi MLP chạy đa luồng OpenBLAS tranh CPU với Ollama.
- **Điểm chặn gỡ recovery trong sandbox:** `scripts/collect_labels_extended.py propose` gọi `journalctl --user -u ollama.service`, bị `PermissionError: [Errno 13] Permission denied: 'journalctl'` trong môi trường snap. Không bypass guard; người dùng chạy `propose` + `apply` trực tiếp ngoài terminal host để gỡ chặn sạch.

---

## 2. Kiểm chứng

- **Targeted pytest (8 suites):** **182/182 PASS (11,60s)** (`test_threshold_router.py`, `test_cascade_router.py`, `test_eda_and_baselines_diagnostic.py`, `test_tfidf_router.py`, `test_embed_router.py`, `test_export_diagnostic_models.py`, `test_prepare_kaggle_bundle.py`, `test_collection_local_recovery.py`).
- **Benchmark R6/R7 (`OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1`):** chạy sạch trong `51s`, `0` lỗi, `val_rows_loaded=0`, `test_rows_loaded=0`.

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:** Kết quả R6/R7 là chẩn đoán trên `train438` OOF (`0 val/test`, `modeled_non_billed`), chưa phải đánh giá `val`/`test`. Không chạy train MLP đa luồng song song với Ollama CPU.
- **Bước tiếp theo:** (1) Người dùng gỡ chặn chunk 54 từ terminal host (khi Ollama idle) để chạy tiếp `LABEL-01` từ chunk 55 trước `21:50+07` hôm nay; (2) Review & merge PR #13 khi sẵn sàng.
