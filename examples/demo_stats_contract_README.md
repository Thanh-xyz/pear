# AP178 — hợp đồng renderer `/stats` offline

`demo.app.format_stats_markdown` chấp nhận mapping (kể cả `UserDict`). Payload
khác mapping trả cảnh báo cố định, không phản chiếu nội dung từ backend.
Container tầng sai kiểu được xem là thiếu; từng ô không hợp lệ hiển thị `unknown`.

- Count: chỉ built-in integer không âm và biểu diễn an toàn; không nhận bool,
  float, string hoặc integer gây overflow trong kiểm finite.
- Chi phí và latency: số JSON hữu hạn không âm; cache rate trong `[0,1]`,
  phần trăm tầng trong `[0,100]`. Không ép chuỗi, clamp hay suy số liệu mới.
- Tiết kiệm USD và phần trăm là số hữu hạn **có dấu**: âm hợp lệ và được giữ.
- `total_cost_usd=null` vẫn là unknown dù `known_cost_usd` có giá trị;
  zero quan sát được vẫn hiển thị zero. Không sửa payload hoặc backend.
- Trường thiếu hiển thị unknown, không mặc định bằng 0. Không đối soát lại
  count, phần trăm hay phân vị; đây là renderer, không phải bộ sửa thống kê.

Kiểm chứng:

```sh
.venv/bin/python -m pytest tests/test_demo_stats_contract.py tests/test_demo_numeric_contract.py tests/test_demo_ui_wiring.py tests/test_demo_response_envelope.py
git diff --check
```

Tests renderer dùng dữ liệu tổng hợp. Tests wiring gọi callback được đăng ký
qua fake Gradio và transport giả, chặn HTTP/socket, không mở server hoặc mạng.
Đây chỉ là nghiệm thu **hợp đồng renderer offline** của tab Thống kê week06,
không phải nghiệm thu UI thật/browser, API live hay chất lượng model. Usage,
pricing và chi phí live chưa đo là `unknown`; không đổi hợp đồng envelope chat
của AP168 hoặc định nghĩa ba tầng/routing.
