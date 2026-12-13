# Báo cáo đợt thực hiện: Benchmark thực tế `R3 BGE-M3` (6 biến thể) & Đối chiếu R1 vs R2 vs R3 trên 358 nhãn `train`

- **Run:** `104928-297630-r3-bge-m3-benchmark-train358`
- **Ngày giờ (VN):** `2026-12-10 10:49:28+07:00`
- **Nhánh Git (local):** `main` (chưa commit/push/merge)
- **Phạm vi:**
  1. Xác minh bộ embedding thực tế `BAAI/bge-m3` encode trên Kaggle GPU Tesla T4 (`data/processed/emb_bge-m3.npy`, shape `(2995, 1024)`, `float32`, 100% finite, L2 norm `1.0000`, khớp SHA-256 `f551a9da...` trong `emb_manifest.json`).
  2. Triển khai `scripts/audit_r3_embed.py` và chạy đối chiếu công bằng cùng 5-fold `GroupKFold` OOF cho **8 router** (`R1_tree`, `R2_tfidf_binary`, và 6 biến thể `R3` `BAAI/bge-m3`: `logreg`/`mlp`/`knn20` × có/không ghép 22 đặc trưng thủ công) trên **358 nhãn `train` / 349 nhóm** (`db1c74c9...`, 0 `val`, 0 `test`, 0 rò rỉ nhóm).
  3. Vá lọc mốc `>= attempt.created_at` trong `src/collection_local_recovery.py`, gỡ chặn thành công chunk 40 (`manual_blocked=False`, `1.019` complete / `1` `deferred_local_http_500` / `7.755` pending) và khởi chạy tiếp chunk 41.

---

## 1. Kết quả đã xác minh (`n=358 train`, `diagnostic_only=true`, `modeled_non_billed` USD)

### Baselines trên 358 câu `train`
- `B0_local`: `195/358 (54,47%)`, `$0,000000` (0% B2)
- `B1_flash`: `349/358 (97,49%)`, `$0,070373` (48,4% B2)
- `B2_pro`: `354/358 (98,88%)`, `$0,145438` (100% B2)
- `Oracle`: `357/358 (99,72%)`, `$0,042274` (29,1% B2; Local/Flash/Pro = `195/157/6`)

### Bảng so sánh 8 Router (5-fold `GroupKFold` OOF, cùng 5 fold, 0 `val`/`test`)

| Router | AUC Local | AUC Flash | AUC Pro | Acc @ $\tau=0,5$ | Cost @ $\tau=0,5$ (% B2) | APGR | APGR (obs) | CPT-50 | CPT-80 | Acc @ $\le 30\%$ B2 | Clf CPU p50 (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `R1_tree` | 0,5946 | 0,5322 | 0,4350 | 72,35% (259) | $0,03329 (22,9%) | 0,7161 | 0,5239 | 0,2966 | 0,4510 | 78,21% | 5,02 |
| `R2_tfidf_binary` | 0,6751 | 0,2553 | 0,3531 | 75,98% (272) | $0,03121 (21,5%) | 0,7562 | 0,5196 | 0,2902 | 0,4194 | **83,24%** | 1,80 |
| `R3_bge_logreg` | 0,6522 | 0,3661 | 0,2818 | 74,02% (265) | $0,02990 (20,6%) | 0,7501 | 0,5003 | 0,2754 | 0,4455 | 81,84% | **0,47** |
| `R3_bge_logreg+feat` | 0,6279 | 0,4295 | 0,3256 | 77,37% (277) | $0,03632 (25,0%) | 0,7298 | 0,5252 | 0,2497 | 0,4289 | 79,89% | 2,74 |
| `R3_bge_mlp` | **0,6832** | **0,5985** | **0,6610** | **80,73% (289)** | $0,03929 (27,0%) | 0,7056 | 0,5589 | 0,2398 | `null` | **83,24%** | 0,52 |
| `R3_bge_mlp+feat` | 0,6618 | 0,4938 | 0,5975 | 77,37% (277) | $0,03452 (23,7%) | 0,6980 | 0,5707 | **0,2306** | `null` | 82,68% | 3,13 |
| `R3_bge_knn20` | 0,6528 | 0,5081 | 0,4336 | 74,58% (267) | $0,02830 (19,5%) | **0,7601** | **0,6119** | 0,2465 | **0,3699** | 79,89% | 1,57 |
| `R3_bge_knn20+feat` | 0,6458 | 0,5465 | 0,3870 | 73,18% (262) | $0,02675 (18,4%) | 0,7568 | 0,5855 | 0,2621 | 0,4272 | 79,05% | 4,21 |

- **Độ trễ encode thực tế `BAAI/bge-m3` (`emb_manifest.json`):** Tesla T4 GPU `p50 = 20,98 ms` (`p95 = 34,14 ms`), CPU `p50 = 332,89 ms` (`p95 = 496,30 ms`); tổng thời gian encode 2.995 câu trên T4 là `52,02 s`.
- **Phát hiện khoa học nổi bật:**
  1. **`R3_bge_knn20`** đạt đường cong Pareto tốt nhất (`APGR = 0,7601`, `APGR_obs = 0,6119`, `CPT-80 = 0,3699`), nhỉnh hơn `R2_tfidf_binary` (`0,7562`, `CPT-80 = 0,4194`) và vượt xa `R1_tree` (`0,7161`).
  2. **`R3_bge_mlp`** đạt khả năng phân biệt tốt nhất trên cả 3 tầng (`AUC Local = 0,6832`, `Flash = 0,5985`, `Pro = 0,6610`) và độ chính xác cao nhất tại $\tau=0,5$ (**80,73%** ở 27,0% chi phí B2), hòa `R2_tfidf_binary` tại `Acc @ <=30% B2 = 83,24%`; tuy nhiên xác suất chưa hiệu chỉnh (quá sắc) khiến không chạm ngưỡng `CPT-80` trong $\tau \le 0,95$ — là động lực trực tiếp cho bước hiệu chỉnh xác suất (calibration) ở Tuần 5.
  3. Ghép 22 đặc trưng thủ công (`+feat`) làm giảm nhẹ `AUC Local`, `APGR` và `Acc @ <=30% B2` ở cả 3 head R3 trên cỡ mẫu `n=358`, đồng thời tăng ~2,2–2,6 ms độ trễ CPU.

- **Artifact (`data/processed/audits/2026-12-10/r3-bge-m3-train358/`):**
  - `audit.json` (`sha256: c48d69a4...`, `allow_nan=False`)
  - `summary_table.csv` (`sha256: e5c0bfe2...`)
  - `pareto_r1_r2_r3_train358.png` (`sha256: 8aa700ca...`)

---

## 2. Kiểm chứng

- **Pytest kết hợp (7 suites):** **161/161 PASS (5,12s)**.
- **`git diff --check`:** PASS; **`scripts.check_agents`:** PASS (`agents=8`, `concurrency=3`).
- Kiểm khớp SHA-256 `emb_bge-m3.npy` (`f551a9da...`) và `emb_bge-m3_ids.json` (`4ff5ff22...`), 0 `val`/`test`, 0 rò rỉ nhóm.

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:** Chẩn đoán trên `358` câu `train` OOF (`modeled_non_billed`), chưa tune/đánh giá `val`/`test`; `AUC Flash`/`Pro` còn nhiễu do mất cân bằng lớp (`349/358` và `354/358` dương tính).
- **Bước tiếp theo:** Tiếp tục chạy `LABEL-01` chunk 41+ ở nền; cập nhật thêm kết quả R3 thực tế vào `docs/templates/notes/methods.md` hoặc push PR khi người dùng yêu cầu.
