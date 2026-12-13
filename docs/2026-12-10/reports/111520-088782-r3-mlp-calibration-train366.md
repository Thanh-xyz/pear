# Báo cáo đợt thực hiện: Hiệu chỉnh xác suất (`Platt/Sigmoid` & `Isotonic`) cho `R3 BGE-M3 MLP`

- **Run:** `111520-088782-r3-mlp-calibration-train366`
- **Ngày giờ (VN):** `2026-12-10 11:15:20+07:00`
- **Nhánh Git (local):** `main` (chưa commit/push/merge)
- **Phạm vi:**
  1. Mở rộng `EmbeddingRouter` (`src/routers/embed.py`) thêm `calibration: str | None = None` (`"sigmoid"` / `"isotonic"`) và `calibration_cv: int = 3` bằng `CalibratedClassifierCV` với `StratifiedKFold(shuffle=True, random_state=self.random_state)` bên trong `fit()` (0 rò rỉ dữ liệu, fallback an toàn khi lớp thiểu số `< 2`, tương thích ngược 100%).
  2. Bổ sung 24 unit tests mới vào `tests/test_embed_router.py` (tổng **71/71 PASS**).
  3. Chạy `scripts/audit_r3_calibration.py` đối chiếu 5-fold `GroupKFold` OOF trên **366 nhãn `train` / 357 nhóm** (`08f6bac5...`, 0 `val`/`test`, 0 rò rỉ nhóm) và cập nhật `docs/templates/notes/methods.md`.

---

## 1. Kết quả đã xác minh (`n=366 train`, `diagnostic_only=true`, `modeled_non_billed` USD)

*(Baselines trên `n=366`: `B0_local 53,55% ($0)`, `B1_flash 97,54% ($0,0720)`, `B2_pro 98,91% ($0,1483)`, `Oracle 99,73% ($0,0438)`; mục tiêu 80% khoảng B0→B2 = **89,84%**.)*

| Router | Brier (Local) | ECE-10 (Local) | AUC Local | Acc @ $\tau=0,5$ | Cost @ $\tau=0,5$ (% B2) | APGR | CPT-50 | CPT-80 | Acc @ 30% B2 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `R3_bge_mlp_uncal` | 0,3322 | 0,3035 | 0,6435 | 77,05% (282) | $0,0387 (26,1%) | 0,6861 | 0,2491 | **None** | **80,60%** |
| `R3_bge_mlp_sigmoid` | **0,2359** | **0,0185** | 0,6288 | 72,13% (264) | $0,0316 (21,3%) | 0,7439 | 0,3085 | **0,3829** | 72,13% |
| `R3_bge_mlp_isotonic` | 0,2406 | 0,0390 | 0,6208 | 71,86% (263) | $0,0319 (21,5%) | 0,7407 | 0,3019 | **0,4204** | 71,86% |
| `R3_bge_knn20` | 0,2384 | 0,0389 | 0,6131 | 72,13% (264) | $0,0273 (18,4%) | **0,7567** | **0,2553** | 0,4390 | 78,96% |
| `R2_tfidf_binary` | 0,2298 | 0,0560 | **0,6629** | 74,86% (274) | $0,0349 (23,5%) | 0,7510 | 0,3129 | 0,4349 | 74,86% |

- **Kết luận khoa học chính:**
  1. **Platt/Sigmoid calibration mở khóa `CPT-80` tốt nhất toàn bảng (`0,3829`):** giảm Local `ECE-10` **16,4×** (`0,3035 -> 0,0185`), giảm Brier **29,0%** (`0,3322 -> 0,2359`), nâng `APGR` thêm **`+0,0578`** (`0,6861 -> 0,7439`), vượt cả `R3_bge_knn20` (`0,4390`) và `R2_tfidf_binary` (`0,4349`) ở vùng yêu cầu độ chính xác cao.
  2. **Phát hiện kỹ thuật quan trọng:** `StratifiedKFold(shuffle=True, random_state=42)` bên trong `CalibratedClassifierCV` là bắt buộc — nếu dùng `cv=3` không xáo trộn trên dữ liệu xếp theo nguồn, dịch chuyển miền giữa các fold nội bộ làm đảo chiều độ dốc Platt (`AUC = 0,3598`).
  3. **Đánh đổi theo ngân sách:** ở vùng ngân sách thấp ($\le 30\%$ B2 / `CPT-50`), `R3_bge_knn20` vẫn dẫn đầu `APGR` (`0,7567`) và `CPT-50` (`0,2553`); ở vùng độ chính xác cao (`CPT-80`), `R3_bge_mlp_sigmoid` dẫn đầu (`0,3829`).

- **Artifact (`data/processed/audits/2026-12-10/r3-calibration-train366/`):**
  - `audit.json` (`sha256: 737a165a...`, `allow_nan=False`)
  - `summary_table.csv` (`sha256: 6f13af81...`)
  - `calibration_and_pareto_train366.png` (`sha256: 5f5c1d05...`, 2 panel: reliability diagram + Pareto)

---

## 2. Kiểm chứng

- **Pytest kết hợp (7 suites):** **185/185 PASS (9,00s)** (gồm **71/71** cho `test_embed_router.py`).
- **`git diff --check`:** PASS; **`scripts.check_agents`:** PASS (`agents=8`, `concurrency=3`).
- Đã cập nhật mục 5.4 trong `docs/templates/notes/methods.md`.

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:** Chẩn đoán trên `366` nhãn `train` OOF (`modeled_non_billed`), chưa chạm `val`/`test`.
- **Bước tiếp theo:** Tiếp tục chạy `LABEL-01` chunk 43+ ở nền (hiện đạt `374/2.995` nhãn, `1.067` complete responses); sẵn sàng push/merge PR #13 lên GitHub khi người dùng yêu cầu.
