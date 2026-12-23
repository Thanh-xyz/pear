# AP346 — hợp đồng kiểu feedback Verify (offline)

Phạm vi: kiểm cấu trúc trường `loi` trong JSON Verify của ô Verify tuần 5
dòng 30; **không xác minh toán học**, độ đúng của Verify trên dữ liệu thật,
gold hay chất lượng lời giải. Mọi verdict/response trong test đều được lập trình
sẵn, không gọi API model.

- Khi có `loi`, chỉ chấp nhận chuỗi, kể cả khi `hop_le` là `true`.
- Object, list, số nguyên/thực, bool và null tạo `verify_unknown`,
  `verify_passed=None`; dừng trước retry Solve hoặc Tutor.
- Chuỗi feedback được chuyển nguyên văn, không stringify hay strip.
- Chuỗi rỗng hoặc không có `loi` giữ tương thích: khi `hop_le=false`, dùng
  feedback mặc định hiện hành; khi `hop_le=true`, tiếp tục bình thường.
- Giữ response, parsed JSON và telemetry trên trace Verify thực tế. Usage/cost
  chưa biết vẫn là `None`, không thay bằng số 0 hoặc thêm lời gọi giả.
- Test ProxyPipeline hỏi lại cùng câu chứng minh response bị từ chối không
  được cache. Test cũng kiểm phản hồi sai kiểu tại Verify vòng sau.

Chạy từ thư mục gốc repo:

```bash
.venv/bin/python -m pytest tests/test_verify_feedback_type_contract.py
```

Các test chặn socket/default client và dùng client giả được inject. Không đổi
parser JSON chung, prompt, quy tắc chấm đáp án, routing hay dữ liệu thu nhãn.
