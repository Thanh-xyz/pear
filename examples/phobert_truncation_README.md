# AP219 — dữ kiện hậu tố bị mất do truncation (offline)

Chạy từ root repo:

```bash
.venv/bin/python -m examples.phobert_truncation_offline
.venv/bin/python -m pytest tests/test_phobert_truncation_offline.py tests/test_phobert_tokenizer_boundary.py -q
```

Ví dụ gọi `PhoBERTRouter.route` với loader PyTorch và ONNX production, lazy load
qua module `torch`, `transformers`, `onnxruntime` giả; không truyền `logits_fn`.
Mọi `from_pretrained` phải nhận `local_files_only=True`. Không tải checkpoint,
không dùng API, cấm socket trong lúc loader/inference; file graph tạm là placeholder.
Chạy standalone: module patch tạm có phạm vi process, không dùng đồng thời với
luồng inference thật. Không sửa module production hoặc default `max_length=256`.

## Quy tắc công khai, không phải tokenizer PhoBERT thật

Tách bằng `str.split()` (whitespace), vocabulary cố định `đệm=3`, `2=4`, `9=5`;
thêm **hai** special token BOS=1/EOS=2, PAD=0. Right truncation giữ tối đa
`max_length - 2` content token rồi mới thêm BOS/EOS, padding theo batch.
Không mô phỏng BPE, tách từ tiếng Việt hoặc special token thực tế của PhoBERT.
`word_segment=False` giữ nguyên toàn bộ chuỗi; đây là isolation test truncation,
không phải kiểm chất lượng tiền xử lý.

Sáu câu cố định, mỗi câu có 8 content token (10 tính cả special), gồm ba cặp
chỉ khác số `2`/`9`. Dữ kiện ở vị trí content **5, 6, 7** (đánh số từ 1): trước,
đúng sát và sau biên content 6 khi `max_length=8`. Hai câu của mỗi cặp có tiền tố
giống nhau; khi dữ kiện vị trí 7 bị cắt, **toàn bộ input_ids và attention_mask**
đến model giả giống nhau. Tăng cửa sổ fixture lên 10 giữ lại cả hai số và khôi
phục khác biệt. Các vị trí 5/6 là đối chứng dữ kiện vẫn nằm trong cửa sổ.

Model giả chỉ đọc tensor: thấy id=4 trả logits `[4,-4,-4]`, thấy id=5 trả
`[-4,4,-4]`, không thấy cả hai trả `[-4,-4,4]`. Router thật áp dụng sigmoid,
ngưỡng 0.5 và routing hiện hành (0 Local, 1 Flash, 2 Pro); quy tắc giả không phải
nhãn gold, năng lực giải toán hay độ khó bài. Không thay định nghĩa ba tầng.

## Đầu ra và giới hạn

JSON có bảng pandas `details` (24 hàng: 6 câu × 2 cửa sổ × 2 backend), ID,
SHA-256 UTF-8 của nguyên câu, câu gốc, token gốc/giữ/bỏ (bao gồm hai special,
không tính padding), tensor model nhận, trạng thái giữ dữ kiện và routing.
`traces` ghi batch thực đi vào tokenizer và loader đã dùng. Trong mỗi backend,
cửa sổ 8 làm cặp hậu tố nhập một quyết định `[2,2]`, còn hai cặp đối chứng
là `[0,1]`; cửa sổ 10 cho cả ba cặp `[0,1]`.

Chỉ chứng minh cơ chế mất thông tin trong fixture qua loader thật, **không**
suy ra tỷ lệ lỗi, accuracy, latency hay mức mất token trên tokenizer/checkpoint
PhoBERT thật. Các số đo thật chưa thực hiện là `null`/unknown. Chưa nghiệm thu
model thật, notebook R4 hay inference CPU thật; không đề xuất tự tăng cửa sổ
production từ thí nghiệm này. AP180 kiểm hợp đồng loader tổng quát, AP206 kiểm
nhiễu logits; AP219 bổ sung regression mất dữ kiện ở biên tokenizer.
