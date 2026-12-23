# AP407 — hợp đồng đầu ra segmenter PhoBERT (offline)

`segment_vietnamese_for_phobert` yêu cầu mỗi lần segmenter nhận đoạn văn
không rỗng phải trả `str` không rỗng sau `strip()`. `None`, số, list và bytes
gây `TypeError`; chuỗi rỗng/chỉ whitespace gây `ValueError`. Thông báo đều
nêu `segmenter output must be a nonempty string (not whitespace-only)`.
Exception do chính segmenter ném được truyền nguyên trạng, không fallback.

Các đoạn TeX, lệnh và biểu thức số được bảo vệ không đi qua segmenter.
Chuỗi hợp lệ vẫn strip đầu/cuối rồi ghép với khoảng cách giữa các vùng.
`word_segment=False` giữ nguyên input; khi không có segmenter/pyvi vẫn giữ
hành vi chuẩn hóa whitespace sẵn có. Đoạn trống/không có chữ không gọi segmenter.

`predict_proba` tiền xử lý toàn bộ một batch trước khi gọi logits/tokenizer.
Nếu một phần tử không hợp lệ, batch đó không có lượt logits; các batch hợp lệ
đã chạy trước đó không được rollback. Task này không thay lazy loading:
loader có thể chạy trước preprocessing khi chưa inject `logits_fn`.

## Kiểm offline

```bash
.venv/bin/python -m pytest tests/test_phobert_segmenter_output_contract.py tests/test_phobert_router.py tests/test_phobert_preprocessing_example.py tests/test_phobert_tokenizer_boundary.py -q
.venv/bin/python -m py_compile src/routers/phobert.py
git diff --check
```

Test mới dùng segmenter/logits giả, không tải checkpoint hay backend nặng.
Các test boundary hiện có dùng tokenizer/runtime giả. Không có API live.
Bằng chứng bổ sung cho ô inference CPU **week04:26** chỉ là hợp đồng
preprocessing offline, không đóng toàn ô: chưa nghiệm thu checkpoint CPU,
chưa đo latency thật (unknown), chưa nghiệm thu so sánh simulator.
Coordinator giữ quyền cập nhật checklist sau review độc lập.

Kết quả thực chạy và hash: `data/processed/autopilot/20261222-sol2/artifacts/AP407/report.md`.
