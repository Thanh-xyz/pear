# Hybrid cascade: hợp đồng telemetry số hữu hạn

`src/routers/hybrid_cascade.py` là adapter offline: dự đoán tier 2 gọi Pro trực
tiếp; tier 0/1 chuyển cho cascade callback. Hợp đồng này không đổi dispatch,
threshold, answer, final_tier hoặc thứ tự model call.

- Mỗi cost/latency hợp lệ là số thực hữu hạn, không âm; zero thật được giữ.
  Thiếu, malformed, boolean, âm hoặc không hữu hạn được chuẩn hóa thành `None`.
- `cost_usd` và `model_latency_s` chỉ cộng từng model step đúng một lần.
  Aggregate callback cung cấp không phải nguồn cộng thêm hoặc fallback.
- Nếu một thành phần unknown, tổng tương ứng là `None`. Nếu mọi thành phần
  hữu hạn nhưng tổng float overflow, tổng cũng là `None` (`null` trong JSON),
  không phải Infinity/NaN hoặc zero. Các step hợp lệ vẫn được giữ nguyên.
- `latency_s` cộng router overhead với model latency đúng một lần và kiểm lại
  tính hữu hạn của tổng. Overflow chỉ ở phép cộng này không làm mất hai số đo
  thành phần hữu hạn; chỉ `latency_s` trở thành `None`.
- Không clamp, thêm số đo giả hoặc suy token/usage từ cost. Schema public giữ
  nguyên. Metadata tùy ý từ callback không được adapter làm sạch đệ quy; callback
  vẫn chịu trách nhiệm về các trường bổ sung ngoài cost/latency.

Kiểm offline: `.venv/bin/python -m pytest tests/test_hybrid_cascade.py`.
Fixture cực trị dùng `sys.float_info.max`, kiểm kết quả bằng
`json.dumps(result, allow_nan=False)`, cả cascade và direct-Pro; giữ regression
zero, unknown, telemetry thông thường và dispatch. Đây chỉ là kiểm an toàn số,
không phải phép đo latency thực hoặc kết luận trade-off model tuần 4.
