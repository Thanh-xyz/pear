# Đối chiếu backend judge — AP273

Mở [notebook](../notebooks/llm_backend_disagreement_offline.ipynb), chọn kernel
Python của `.venv`, **Restart Kernel → Run All**. Chạy được từ repo root hoặc
`notebooks/`. Không đọc cấu hình/key và không gọi provider.

Notebook gọi đúng [helper AP213](llm_judge_backend_disagreement_offline.py)
`run_experiment()` một lần: 6 ID ghép one-to-one, 12 fake client calls. Không đổi
prompt/threshold, parser, gold hay quy tắc routing. Manifest hiện hash questions,
few-shot, response schedule và hash manifest tổng hợp; fixture xác định, không RNG.

- Bảng từng ID: difficulty, tier, parser/fallback và overhead từng backend.
- `select_pairs(mode)` nhận `all`, `tier_disagreement`,
  `difficulty_disagreement`, `parse_error`; chỉ đọc bảng cache và trả bản sao.
  Sau Run All có thể chạy lại riêng cell bảng với `FILTER` khác, không rerun startup.
- Hai ma trận local (hàng) × Flash (cột), kèm colorbar đơn vị số cặp: 6 cặp tất cả
  và 4 cặp parse hợp lệ. Bất đồng tier: **1/6** tất cả, **1/4** hợp lệ.
  Agreement difficulty: **2/4** hợp lệ. Hai cặp không hợp lệ bị loại khỏi mẫu số
  difficulty; đồng fallback không được coi là agreement hợp lệ.
- Cost/latency là **synthetic response metadata**, không mạng/hóa đơn.
  Metadata biết 5/6 calls/backend: known subtotal USD 0.015 / 0.045;
  total cost null do thiếu metadata. Mean latency 0.03 / 0.06 giây trên 5 calls
  có metadata, không phải benchmark. Giá/latency thực unknown/null.
- `not_reviewed` không phải human review; correctness `not_observed`.
  Agreement không chứng minh backend tốt hơn. **Chưa có val thật**.

Kiểm (bao gồm Run All kernel sạch có chặn network/default client):

```bash
.venv/bin/python -m pytest tests/test_llm_backend_disagreement_notebook.py tests/test_llm_judge_backend_disagreement_offline.py -q
git diff --check
```

Phạm vi đóng: giao diện replay offline week04:34–35, không tick chạy val thật.
