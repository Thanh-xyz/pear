# AP276 — Tutor agreement sensitivity notebook

Mở [`../notebooks/tutor_agreement_sensitivity_offline.ipynb`](../notebooks/tutor_agreement_sensitivity_offline.ipynb), chọn kernel của `.venv`, Restart & Run All. Chạy được từ repo root hoặc `notebooks/`. Notebook gọi đúng `run_example()` AP211 một lần; bộ lọc `select_view(arm=None, mode='all')` chỉ đọc kết quả cached và trả bản sao.

- Bảng 4 trục rubric và tổng: số cặp/ô kỳ vọng, coverage, exact agreement, signed difference (judge − reference), MAE (điểm), Pearson/Spearman khi helper cung cấp. Correlation theo mode không được helper cung cấp: giữ null, không tự tính.
- Một hình bốn panel có thang điểm 1–5, y=x, legend và mẫu số. Các chấm trùng không jitter; không dùng số chấm nhìn thấy để suy số cặp.
- Identical và level_shift đều correlation 1 nhưng equality khác nhau; ceiling equality 1 với correlation null/undefined; partial 27/32 ô và unsupported, không impute hay tính correlation trên phần còn lại.
- SHA-256 được tính trên toàn bộ output AP211 bằng JSON sort_keys=True, ensure_ascii=False, allow_nan=False (UTF-8). Fixture hoàn toàn deterministic; seed không áp dụng. Không in toàn packet hay phiếu.
- `human_review_count=0`, `live_calls=0`. Phiếu fixture giữ nguyên metadata synthetic; mẫu tự chọn mặc định `not_reviewed`. Same-family bias chưa được đo bằng synthetic. Không chứng nhận chấm 20 câu thật hoặc agreement người–LLM; chỉ hoàn tất phần minh họa giới hạn agreement offline week05:50–51.

Kiểm offline:

```sh
.venv/bin/python -m pytest tests/test_tutor_agreement_sensitivity_notebook.py tests/test_tutor_agreement_sensitivity_offline.py -q
git diff --check
```
