# Báo cáo đợt thực hiện: Triển khai offline Prompt Chaining (`C0–C3`, `C2-mix`) & Math-Safe Semantic Cache

- **Run:** `140117-340108-chains-c0-c3-and-math-safe-cache-offline-prep`
- **Ngày giờ (VN):** `2026-12-13 14:01:17+07:00`
- **Nhánh Git (local):** `feat/r6-r7-offline-and-chunks-54` (chỉ local, chưa commit/push/merge)
- **Phạm vi:** Chuẩn bị trước toàn bộ khung mã nguồn offline, nhẹ CPU (0 gọi API cloud, 0 động vào `val`/`test`) cho 2 hạng mục cốt lõi của Tuần 5:
  1. **`CHAIN-01/OFFLINE-PREP` (`src/chains/`):** 4 prompt tiếng Việt bảo toàn LaTeX (`analyze.txt`, `solve.txt`, `verify.txt`, `tutor.txt`) + engine `src/chains/chain.py` hỗ trợ `C0`, `C1`, `C2`, `C2-mix` (Analyze/Verify bằng `flash`, Solve bằng `pro`), `C3`/`C3-mix` (chế độ `full` & `hint`), cộng dồn token/cost/latency và giữ nguyên `None` khi cost/token `unknown`, ghi `StepTrace` từng bước, dùng `.replace(...)` an toàn với ngoặc nhọn LaTeX (`\frac{...}{...}`).
  2. **`CACHE-01/OFFLINE-PREP` (`src/cache.py`):** `SemanticCache` kết hợp exact normalized-text lookup + cosine similarity trên embedding chuẩn hóa L2 (`threshold=0.95`) + bộ lọc an toàn Toán học **`require_same_numbers=True`** (trích chữ ký số chuẩn hóa dấu phẩy thập phân, chặn false hit khi hai bài toán chỉ đổi 1 con số dù cosine = `1.0`).

---

## 1. Kết quả đã xác minh

- **Prompt Chaining (`src/chains/chain.py` + `tests/test_chains.py`):**
  - Kiểm thử mock đầy đủ `C0`, `C1`, `C2-mix` (Analyze `flash` → Solve `pro` sai → Verify `flash` bắt lỗi & chèn feedback → Solve `pro` sửa đúng → Verify `flash` pass), `C3-mix` (`hint` mode), xử lý an toàn JSON hỏng ở bước Verify, và kiểm thử đề có LaTeX `\frac{2x}{1} = 10`.
  - Bắt & sửa ngay bug ban đầu do `.format(...)` đụng ngoặc nhọn JSON/LaTeX trong `analyze.txt`/`verify.txt` → chuyển sang `.replace(...)` an toàn tuyệt đối.
- **Math-Safe Semantic Cache (`src/cache.py` + `tests/test_cache.py`):**
  - Kiểm thử exact hit, paraphrase semantic hit (`cosine > 0.99`), và **chặn false hit khi đổi số** (`"Tính tổng 12 và 35"` vs `"Tính tổng 12 và 36"`, `cosine=1.0`, `rejected_number_mismatch=True`).
  - **Đo tốc độ tra cứu thực tế trên 1.000 vector `emb_bge-m3.npy` (100 truy vấn, CPU 1 luồng):** **`p50 = 0,094 ms`**, **`p95 = 0,127 ms`** (thấp hơn rất nhiều so với mục tiêu `< 50 ms`).

---

## 2. Kiểm chứng

- **Targeted pytest (5 suites mới):** **16/16 PASS (1,15s)** (`test_chains.py`, `test_cache.py`, `test_threshold_router.py`, `test_cascade_router.py`, `test_eda_and_baselines_diagnostic.py`); tổng 10 suites router/EDA/chains/cache/export/kaggle/recovery = **189/189 PASS**.
- **CPU:** chạy 1 luồng (`OPENBLAS_NUM_THREADS=1`), không chạy song song với Ollama, 0 tiến trình nền.

---

## 3. Giới hạn & Bước tiếp theo

- **Giới hạn:** Mới hoàn tất khung mã nguồn & unit tests offline (`mock` client, chưa chạy `C0–C3` live trên tập câu khó `val` nhãn 2–3 và chưa đánh giá rubric Tutor / cặp paraphrase thật). `LABEL-01` chunk 54 vẫn đang dừng ở **439/2.995 nhãn** chờ gỡ chặn `journalctl` ngoài terminal host.
- **Bước tiếp theo:** (1) Gỡ chặn chunk 54 ngoài terminal host để chạy tiếp `LABEL-01` từ chunk 55; (2) Chuẩn bị khung offline `proxy/` (FastAPI `/v1/chat/completions`, `/stats`, `/health`, SQLite `store.py`) hoặc review/merge PR #13.
