# AP261 — giao diện cắt token offline

Notebook: [87_phobert_truncation_offline.ipynb](../notebooks/87_phobert_truncation_offline.ipynb).
Gọi trực tiếp `examples.phobert_truncation_offline.run_truncation` của AP219,
không sao chép tokenizer/backend hoặc đổi helper/production code.

```bash
.venv/bin/python -m pytest tests/test_phobert_truncation_notebook.py tests/test_phobert_truncation_offline.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/87_phobert_truncation_offline.ipynb --inplace
git diff --check
```

Run All từ kernel sạch, không tải model và không API. Bảng 24 quan sát từ
6 input tất định × 2 max_length × 2 backend giả; bảng parity 12 cặp.
Hash SHA-256 tính trên JSON input `question_cases()` (sort_keys=True,
ensure_ascii=False, UTF-8), không phải checkpoint hash. `review_status=not_reviewed`.
Seed null vì không có lấy mẫu ngẫu nhiên.

`filter_cached(details, backend=None, max_length=None, case=None)` chỉ lọc
DataFrame đã cache và trả bản sao các cột hiển thị; `case` là vị trí dữ kiện
`before/boundary/after`, khác `question_id`. Dùng `case='absent'` để kiểm bảng rỗng.
Không chạy lại harness khi đổi bộ lọc; không cần widget/network.

Hình stacked bar có trục, legend tier, đơn vị số quan sát và mẫu số 12/backend.
`retained_tokens` gồm 2 special tokens, không gồm padding. Dữ kiện sau cửa sổ
6 content tokens bị mất ở max_length=8; max_length=10 giữ đủ 8 content tokens.
Tier là phản ứng theo fixture, không phải kết quả đánh giá đúng/sai.

Chỉ hoàn tất giao diện minh họa offline cho week04 dòng 20–27, không nghiệm thu
Kaggle/PhoBERT CPU, latency/inference thật hoặc đánh giá simulator trên dữ liệu thật.
`measurement_kind=synthetic_tokenizer_truncation`, `real_model_measured=false`,
`real_accuracy=null`, `real_latency_ms=null` — không đổi null thành 0.
AP152 parity model, AP244 batch accounting và AP253 temperature nằm ngoài phạm vi.
