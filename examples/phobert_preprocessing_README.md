# Tiền xử lý PhoBERT: ví dụ tái tạo hoàn toàn offline

Chạy từ thư mục gốc repo với môi trường Python hiện có (cần NumPy/pytest;
không cần torch, transformers, PyVi, tokenizer, checkpoint hoặc mạng):

```bash
.venv/bin/python -m examples.phobert_preprocessing_offline
.venv/bin/python -m pytest tests/test_phobert_preprocessing_example.py tests/test_phobert_router.py
.venv/bin/python -m py_compile examples/phobert_preprocessing_offline.py
```

Module chỉ chạy khi gọi `main`/`run_example`, import không chạy inference.
JSON xuất 7 fixture tổng hợp có ID, input tiếng Việt có dấu, text sau segment,
logits giả và ba xác suất theo thứ tự `local`, `flash`, `pro`, cùng kết quả
một câu/lần. Có inline `$...$`, display `$$...$$`, `\(...\)`, `\[...\]`,
môi trường TeX, lệnh phân số, số thập phân `3,14`/`2.5` và escaped dollar `\$5`.

Ví dụ gọi public `segment_vietnamese_for_phobert`, rồi `PhoBERTRouter` với
`segmenter` và `logits_fn` được tiêm. Segmenter giả chỉ thay hai cụm từ
`Học sinh` → `Học_sinh` và `bằng bao nhiêu` → `bằng_bao_nhiêu`;
không phải bộ tách từ tiếng Việt thật. Không thêm regex hay mở rộng contract
của helper. Test spy kiểm các công thức được giữ nguyên và segmenter chỉ
nhận prose; test subprocess chặn network và import optional ML dependency.

Mặc định batch size 2 tạo các batch `[2, 2, 2, 1]`, giữ thứ tự fixture.
Logits giả tra theo text đã segment (lookup có expected string độc lập với
helper), không phụ thuộc vị trí trong batch. Xác suất được so với sigmoid
từng head ở temperature 1 và so chính xác với chạy từng câu.
Đây là **ba xác suất correctness độc lập**, không softmax hay chuẩn hóa tổng
thành 1; không suy gold hay thay nhãn routing từ các giá trị giả.

`fixture_sha256` băm UTF-8 JSON của tuple fixture (ID, input, logits), với
`ensure_ascii=False`, `separators=(",", ":")`, `allow_nan=False`, không newline.
Output lặp lại có cùng hash và nội dung; thay fixture sẽ đổi hash.

## Giới hạn nghiệm thu week04

Ví dụ minh họa đường tiền xử lý và parity batch offline. Router được cấu hình
`device="cpu"`, `max_length=256`, nhưng callback logits giả **bỏ qua tokenizer**:
không kiểm token count, truncation/padding hay encoder CPU thật.
Không chứng minh parity tách từ train/inference thật, chất lượng PhoBERT,
khả năng nạp checkpoint hoặc parity giữa backend. Không đo latency (trường
`checkpoint_cpu_latency_ms` là `null`, nghĩa là unknown/chưa đo).
AP037 checkpoint và AP071 so backend không thay đổi; không sửa notebook Kaggle.
