# Diễn giải So sánh Auto–Pro khi demo dùng cache

Tab **So sánh (Auto vs Pro)** vẫn gửi hai yêu cầu song song, cùng câu hỏi và
chế độ `full` hoặc `hint`, với model `auto` và `pro`. Badge và hai panel giữ
nguyên. Summary vẫn lấy **Pro − Auto**, không đổi công thức hay hợp đồng HTTP.

- **Auto: cache hit**: Auto dùng lại câu trả lời đã lưu. Pipeline hiện báo cost,
  router và token bằng 0 ở nhánh này; đó không phải chi phí tạo câu trả lời gốc.
  Delta quan sát gồm lợi ích cache, **không phải mức tiết kiệm inference thuần**
  và **không phải so sánh hai lượt inference tương đương**. Độ trễ là số đo của
  yêu cầu hiện tại, không phải thời gian inference gốc.
- **Auto: cache miss · chạy inference**: chênh lệch chỉ mô tả lượt quan sát này;
  không tự chứng minh chất lượng tương đương hay ưu thế ổn định của routing.
- Thiếu cost hoặc latency vẫn hiển thị `unknown`; không thay bằng 0. Dấu delta
  và phần trăm giữ nguyên, kể cả âm; phần trăm không xác định vẫn là `unknown`.

Liên hệ ô tab So sánh của checklist **tuần 6**
([week06](../docs/templates/weeks/week06.md)): khi lặp câu mẫu 01/10 cùng mode
để minh họa cache, đọc trạng thái thực tế trong summary thay vì suy từ thứ tự
request. Với phần thuyết trình/demo dự phòng **tuần 8**
([week08](../docs/templates/weeks/week08.md)), nói rõ cache hit trước khi đọc
delta cho người xem. Đây là minh họa UI, **không phải benchmark chính thức**;
không dùng delta một lượt để kết luận tiết kiệm inference thuần.

Kiểm offline (fake Gradio + transport tổng hợp, không mở server/live):

```bash
.venv/bin/python -m pytest tests/test_demo_compare_cache_context.py tests/test_demo_ui_wiring.py tests/test_demo_numeric_contract.py tests/test_offline_demo_integration.py
.venv/bin/python -m py_compile demo/app.py
git diff --check
```

Thay đổi chỉ thêm ngữ cảnh diễn giải vào callback UI; không đổi cache policy,
thực thi song song, model/mode, JSON envelope hay hiển thị trace nội bộ.
