# PhoBERTRouter: kiểm thử biến hình offline (AP131)

Chạy từ gốc repo:

```bash
.venv/bin/python -m pytest tests/test_phobert_inference_metamorphic.py tests/test_phobert_router.py tests/test_phobert_preprocessing_example.py -q
```

Suite mới có 19 trường hợp với câu tổng hợp tiếng Việt, LaTeX và Unicode.
Logits được tra cứu theo nội dung, không phụ thuộc vị trí/batch/lịch sử gọi;
segmenter là phép thay cụm từ xác định, không phải tokenizer thật.

- 9 trường hợp: ba hoán vị × batch size 1/2/20, hoàn nguyên thứ tự và gọi lại.
- 1 trường hợp: đổi batch size nhiều lần trên cùng instance; câu trùng không kề
  nhau ở các batch khác nhau vẫn có cùng điểm.
- 3 trường hợp: tăng riêng từng head chỉ thay head đó; đối chiếu sigmoid với
  temperature=2, không chuẩn hoá softmax hoặc ép tổng bằng một.
- 4 trường hợp: batch thứ hai sai shape/NaN/+Inf/−Inf phải raise, không chạy
  batch cuối; lần gọi tiếp trên cùng instance khớp instance mới. Kích thước và
  thứ tự lần phục hồi khác lần lỗi; output thành công cũ không bị thay đổi.
- 2 trường hợp: empty input trước/sau inference không gọi logits, không ảnh
  hưởng lần inference tiếp theo.

Fixture tự động chặn import backend tuỳ chọn và đường tải checkpoint.
Không tải weights/tokenizer, gọi API, hay benchmark thời gian. Chỉ xác minh
orchestration NumPy với `device="cpu"` và logits tiêm vào; **không chứng nhận**
checkpoint thật, parity backend thật, AUC, hoặc latency CPU. Không thay production
code, định nghĩa ba tầng hay nhãn routing. Suite bổ sung regression qua nhiều
lần gọi, không lặp ví dụ tiền xử lý AP106 hoặc parity simulator AP065/AP071.
