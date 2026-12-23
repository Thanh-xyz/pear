# AP688 — giao diện truy nguyên tiền xử lý R4 offline

[Notebook](../notebooks/phobert_preprocessing_trace_offline.ipynb) gọi trực tiếp
`examples.phobert_preprocessing_offline.run_example(batch_size=2)` (AP106), vốn gọi
adapter production trong `src/routers/phobert.py`. Không sửa harness/source/test cũ
và không định nghĩa bộ tách từ mới.

## Phạm vi bằng chứng

- Phục vụ **week04:21**: giao diện notebook cho preprocessing trước PhoBERT,
  mục tiêu `vinai/phobert-base-v2`, max length cấu hình 256 và ba head correctness.
- Phục vụ **week04:26** ở mức truy nguyên adapter cấu hình CPU, **không phải**
  chứng nhận inference checkpoint hay CPU latency thật.
- Bảng đủ 7/7 ID synthetic: câu gốc, câu đã tách, công thức nguyên văn,
  cấu hình, batch index/position (zero-based), input backend đã quan sát và
  ba xác suất từ injected logits. Có 6/6 witness công thức; một mẫu decimal/currency.
  HTML escape và `tex2jax_ignore` giữ LaTeX là văn bản đọc được, không render toán.
- Segmenter là toy phrase replacement của AP106; logits/backend là giả.
  Tokenizer không chạy; không có số token hoặc thời gian fixture giả làm đo model.
  Không chạy lại truncation, padding hoặc backend parity. Lời gọi singleton nội bộ
  có sẵn của AP106 được giữ nguyên, không thêm đối chứng mới.
- Provenance synthetic, `not_reviewed`; SHA-256 fixture canonical JSON từ AP106,
  SHA-256 cấu hình canonical JSON UTF-8 (sort_keys, separators `,`/`:`) và source.
  Không dùng ngẫu nhiên (seed null). Usage/cost/latency chưa đo đều null.
- Filter ID chỉ để xem, không biến mẫu thành đã review. Không dùng dữ liệu train/gold.

## Kiểm tra và tái tạo

Từ repo root, sau khi notebook đã có output lưu:

```bash
.venv/bin/python -m pytest tests/test_phobert_preprocessing_trace_notebook.py tests/test_phobert_preprocessing_example.py -q
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/phobert_preprocessing_trace_offline.ipynb
git diff --check
```

Pytest xóa output trong bản sao trước khi chạy kernel sạch. Guard được inject vào
chính kernel con để chặn mạng và import model/tokenizer/segmenter cần tài nguyên;
có probe xác minh guard. Test đối soát cả payload display và từng ô HTML với input,
output và batch capture của harness. Negative controls đổi ID, chuỗi đã tách,
hoặc chỉ HTML đều phải bị phát hiện. Output notebook gốc được đối soát tương tự.

Không đóng ô huấn luyện Kaggle, xuất checkpoint, benchmark CPU thật, chất lượng
tách từ thật hoặc độ chính xác model. Không tải weights/tài nguyên hay gọi live API.
Không có biểu đồ: hai bảng (đầy đủ và filter), mẫu số nêu trong notebook.
