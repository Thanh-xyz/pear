# AP412 — padding / attention mask offline

Mở [notebook](../notebooks/phobert_padding_invariance_offline.ipynb), chọn kernel của
`.venv`, rồi Run All. [Helper](../notebooks/phobert_padding_invariance_view.py) chỉ
dựng tokenizer/session giả và view; inference đi qua
[`PhoBERTRouter`](../src/routers/phobert.py) ONNX production, không dùng `logits_fn`.
Không import transformers/ONNX runtime thật, không model/API/mạng. Sentinel
`model.onnx` rỗng chỉ phục vụ discovery; thư mục tạm được xóa cả khi lỗi.

```bash
.venv/bin/jupyter nbconvert --to notebook --execute --inplace notebooks/phobert_padding_invariance_offline.ipynb
.venv/bin/python -m pytest tests/test_phobert_padding_invariance_notebook.py tests/test_phobert_padding_invariance.py tests/test_phobert_attention_mask_domain.py -q
```

4 IDs × 7 điều kiện = 28 quan sát / 11 session calls. Có 16 cặp bất biến ghép
theo ID: solo so batch size 2/4, đảo thứ tự và thay pad 17 → 97. Bảng per-token
chỉ rõ vị trí 0-based, ID, mask và vùng PAD; token count là tổng mask. Đổi token
attended của `short` phải đổi logits/probability; oracle bỏ qua mask phải phá
bất biến ở 3/4 ID có pad. Captures là feed session thực nhận, được so trực tiếp
với output tokenizer trong regression. Module injection, import/network guards
được phục hồi sau thành công, chạy lại và exception.

Oracle masked-sum có tính chất bất biến theo thiết kế, không phải chứng minh
model thật bất biến. Giả thiết quan trọng: graph/backend tôn trọng attention mask.
Token số không phải tokenizer PhoBERT; tách từ chưa kiểm. Không đo CPU latency,
không checkpoint quality/accuracy, không thay AP403 max_length hay AP368 dtype.
Tất cả mẫu `not_reviewed`, không có gold. Seed null vì fixture xác định, có hash
fixture và source trong output. Ba bảng HTML, không biểu đồ; không cần suy diễn
đơn vị trục. Filter `select_rows` chỉ đọc cache, không gọi inference lại.

Chỉ đề nghị đóng tiểu mục interoperability preprocessing **offline** của R4,
không tick toàn bộ ô CPU/latency tuần 4. Review độc lập do coordinator điều phối.
