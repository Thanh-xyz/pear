# PhoBERT: regression offline tại biên tokenizer/backend (AP180)

Chạy từ thư mục gốc bằng Python của repo:

```bash
.venv/bin/python -m pytest tests/test_phobert_tokenizer_boundary.py tests/test_phobert_inference_metamorphic.py
git diff --check
```

`tests/test_phobert_tokenizer_boundary.py` gọi loader production qua `predict_proba`,
không thay loader bằng `logits_fn`. Monkeypatch cung cấp các module giả `torch`,
`transformers`, `onnxruntime`; chặn import framework/client thật và kết nối socket/DNS.
Thư mục tạm chỉ chứa graph giả không được parse, không có checkpoint thật.
Mọi `from_pretrained` giả đều assert đường dẫn local và `local_files_only=True`;
không có nhánh tải mặc định hoặc skip khi thiếu dependency tùy chọn.

## Phạm vi khóa bằng test

- Hai loader PyTorch và ONNX nhận `padding=True`, `truncation=True`,
  `max_length` cấu hình (8/11), `return_tensors` tương ứng `pt`/`np`.
- Tensor PyTorch được chuyển CPU, model `to`/`eval`, chạy trong inference context.
- ONNX chỉ nhận các input session yêu cầu (1/2/3 input, kể cả thứ tự đảo),
  chuyển từ dữ liệu tokenizer int32 sang int64; input thừa không lọt vào feed.
- Thiếu từng input bắt buộc bị từ chối trước `session.run`; danh sách output rỗng
  bị từ chối bằng RuntimeError rõ ràng.
- Năm câu tổng hợp có độ dài khác nhau, có câu vượt giới hạn; batch 2 hoặc 3
  luôn có batch cuối ngắn. Kiểm toàn bộ IDs/mask/padding và output theo từng hàng,
  không thêm hàng để padding và không đảo thứ tự. Logits giả phụ thuộc nội dung
  IDs sau truncation thay vì vị trí batch.

Tokenizer giả chỉ mô phỏng padding/truncation để kiểm tham số và vận chuyển tensor,
không chứng minh tokenization tiếng Việt hay độ chính xác mô hình thật.
Không đổi production API, nhãn routing, checkpoint manifest hoặc logic lazy-load.
AP131 giữ kiểm bất biến qua `logits_fn`; AP159/AP175 không được nghiệm thu lại ở đây.
Đây chỉ là regression offline cho week04 dòng 26: checkpoint/tokenizer thật,
CPU inference thật, latency, INT8, notebook custom checkpoint và simulator vẫn
cần nghiệm thu riêng. Latency/chi phí thật: `unknown`.
