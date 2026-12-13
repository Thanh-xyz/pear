# Báo cáo đợt thực hiện: Đối chiếu R2 Đa lớp `(a)` vs Nhị phân `(b)` & Ghi chú phương pháp R1–R3

- **Run:** `095630-830794-r2-multiclass-and-methods-notes`
- **Ngày giờ (VN):** `2026-12-10 09:56:30+07:00`
- **Nhánh Git (local):** `main` (sau PR #12 `6111bf7`, chưa commit/push/merge đợt mới này)
- **Phạm vi:**
  1. `ROUTER-02/R2-MULTICLASS-COMPARISON` (Tuần 3, Ngày 3): mở rộng `TfidfRouter` (`src/routers/tfidf.py`) với `mode="multiclass"` (nhãn `0/1/2/3` quy đổi sang xác suất tích lũy từng tầng $P_0 \le P_1 \le P_2$), bổ sung 15 unit tests (`tests/test_tfidf_router.py`), và đối chiếu 5-fold `GroupKFold` OOF + Pareto giữa `(a) multiclass` và `(b) binary` trên cùng 344 nhãn `train` / 335 nhóm (`scripts/compare_r2_modes.py`).
  2. `DOCS-01/METHODS-NOTES-R1-R3` (Tuần 3, Ngày 6–7): biên soạn `docs/templates/notes/methods.md` (227 dòng) làm tài liệu Chương 5 cho toàn bộ khung R1–R3, simulator và Pareto v1.
  3. Ghi nhận nguyên nhân gốc từ log Ollama host (`journalctl --user -u ollama.service`) cho lỗi `http_500` lặp lại trên `vimathqa-vimathqa_train_v1-755/local`: cả chunk 36 và chunk 37 đều trả `POST /api/chat | 500` tại **đúng `n_tokens = 263`** (`148` prompt + `115` token sinh ra ở `temp = 0.000` greedy).

---

## 1. Kết quả đã xác minh

### A. `ROUTER-02/R2-MULTICLASS-COMPARISON` — DONE scoped train344 (`diagnostic_only`, 0 `val`/`test`)
- **Mã nguồn & kiểm thử:**
  - `src/routers/tfidf.py`: thêm `mode: str = "binary"` (`"binary"` | `"multiclass"`), giữ 100% tương thích ngược cho `mode="binary"` và artifact `joblib` cũ.
  - `tests/test_tfidf_router.py`: **50/50 PASS** (+15 test mới cho đơn điệu tích lũy, thiếu lớp, single-class, `save`/`load` roundtrip, kiểm hợp lệ `mode`).
  - `scripts/compare_r2_modes.py`: chạy cùng 5-fold `GroupKFold` (344 dòng `train`, 335 nhóm, 0 `val`/`test`, 0 rò rỉ nhóm), quét 19 ngưỡng $\tau \in \{0,05, \dots, 0,95\}$.
- **So sánh OOF trên 344 nhãn `train` (`modeled_non_billed` USD; billed/hardware `unknown`):**

| Chỉ số | R2 Binary `(b)` | R2 Multiclass `(a)` | Chênh lệch (`a - b`) |
|---|---:|---:|---:|
| `APGR` | **0,753724** | 0,751291 | `-0,002432` |
| `apgr_observed_span` | **0,504270** | 0,492509 | `-0,011762` |
| `CPT(50%)` (thấp hơn = rẻ hơn) | 0,289646 | **0,282633** | `-0,007013` |
| `CPT(80%)` (thấp hơn = rẻ hơn) | 0,436390 | **0,397971** | `-0,038419` |
| `Acc @ 30% B2 cost` | **82,27%** (`0,822674`) | 80,81% (`0,808140`) | `-0,014535` |
| Acc @ $\tau = 0,5$ | 74,42% (`256/344`) | **75,00%** (`258/344`) | `+0,58%` |
| Modeled cost @ $\tau = 0,5$ | **$0,029750** | $0,031622 | `+$0,001872` |
| Local ROC-AUC | 0,6343 | **0,6363** | `+0,0020` |

- **Artifact (`data/processed/audits/2026-12-10/r2-mode-comparison-train344/`):**
  - `comparison.json` (`sha256: d0cfbb196c28e5e8297bb9ed119bd42381d0d414629a230ebdb9d6ea26bb56f9`, `allow_nan=False`)
  - `binary_sweep.csv` (`sha256: c2ab2cfafe46c40ba5ae1531fa413b8cf7ecbedee55f651a5f46e990288b6895`)
  - `multiclass_sweep.csv` (`sha256: 4878bdcac4baaf40718556b448d4ae540a9fb0d7b054094646b370dad1d8a253`)
  - `cost_accuracy_binary_vs_multiclass.png` (`sha256: 4c585761c33ec77a3685efcc58db9e48f32a94ce3860f35e8596f8642bbbb437`)
- **Nhận xét chẩn đoán:** Cả hai chế độ sát nhau trên 344 mẫu `train` OOF (`binary` nhỉnh nhẹ ở `APGR` và `Acc@30%B2`, `multiclass` rẻ hơn ở `CPT(50%/80%)` và đảm bảo đơn điệu $P_0 \le P_1 \le P_2$). Do nhãn `2` (3 mẫu) và nhãn `3` (1 mẫu) cực ít, chưa đủ sức mạnh thống kê để kết luận cuối cùng trước khi đánh giá trên `val`.

### B. `DOCS-01/METHODS-NOTES-R1-R3` — DONE
- Tạo mới `docs/templates/notes/methods.md` (`227` dòng, `sha256: 97897924a506153156676cbf95b75fb201d694be8a049c91e6868592db142f71`, 13/13 liên kết nội bộ tồn tại).
- Phủ đủ 6 phần dùng trực tiếp cho Chương 5: bài toán định tuyến 3 tầng & nhãn `0/1/2/3`, 22 đặc trưng + simulator + định nghĩa toán học Pareto v1, R1 (Rule & Tree), R2 (TF-IDF), R3 (EmbeddingRouter), và kiểm soát rò rỉ dữ liệu + hạng mục còn mở.

---

## 2. Kiểm chứng

- **Pytest kết hợp:** **151/151 PASS (4,59s)** trên 6 bộ test (`test_tfidf_router.py`, `test_embed_router.py`, `test_eval_plots.py`, `test_collection_local_recovery.py`, `test_collection_extended_supervise.py`, `test_worker_orchestrator.py`).
- **`git diff --check`:** PASS (0 lỗi whitespace/EOF).
- **`python3 -m scripts.check_agents`:** PASS (`agents=8`, `concurrency=3`).

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:** Kết quả đối chiếu R2 `(a)` vs `(b)` chỉ mang tính chẩn đoán trên 344 nhãn `train` OOF (`diagnostic_only=true`, `modeled_non_billed`), không chạm `val`/`test`. `LABEL-01` vẫn dừng fail-closed tại `vimathqa-vimathqa_train_v1-755/local` do lỗi Ollama tái lặp định sẵn tại `n_tokens = 263`.
- **Bước tiếp theo:**
  1. Quyết định hướng xử lý lỗi Ollama định sẵn trên `vimathqa-vimathqa_train_v1-755/local` (cập nhật Ollama / bỏ qua slot lỗi có kiểm toán) để nối lại `LABEL-01` (hạn `free-plan-20261210.json` đến `08:35+07` ngày 11/12).
  2. Tuần 3 offline: thử nghiệm tách từ tiếng Việt cho R2 hoặc chuẩn bị chạy encoder thực (`BAAI/bge-m3`) cho R3 trên môi trường có GPU/Kaggle.
  3. Lưu local; chỉ commit/push/merge khi người dùng yêu cầu.
