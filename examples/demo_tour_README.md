# Rehearsal offline bộ 10 câu UI (AP118)

Chạy từ thư mục gốc repo, không cần server, socket, key hoặc tải model:

```bash
.venv/bin/python -m examples.demo_tour_offline --mode both
.venv/bin/python -m examples.demo_tour_offline --mode full
.venv/bin/python -m examples.demo_tour_offline --mode hint
.venv/bin/python -m pytest tests/test_demo_tour_offline.py
```

CLI xuất JSON ra stdout; muốn giữ manifest có thể chuyển hướng đến file riêng.
`run_tour(mode)` cũng trả manifest để kiểm tự động. Mỗi lần gọi mở và đóng
context `create_offline_demo` có cache, SQLite RAM và bộ đếm generator mới.
Luồng thật: `ProxyDemoClient → HTTPX ASGI in-process → proxy → pipeline → cache`,
nhưng router và mọi nội dung generator đều **synthetic**. Không chạy Gradio/uvicorn.

Danh sách lấy trực tiếp từ `demo.app.DEMO_QUESTIONS`, không sao chép. Script
kiểm ID 01–10, 3 easy/4 medium/3 hard và câu 10 trùng nguyên văn câu 01.
Tất cả lượt trong mỗi tour dùng `auto` và cùng mode. Manifest từng lượt ghi
SHA-256 UTF-8 của câu hỏi, `synthetic_difficulty` (độ khó biên tập, **không phải
nhãn router/gold**), mode, tầng trả về, cache hit và call generator tăng thêm.
Router fixture hiện luôn chọn flash, kể cả câu biên tập hard: không chứng minh
được router thật chọn đúng tầng hay UI hiển thị đủ ba tầng.

Câu 01 phải gọi generator trên cache lạnh; câu 10 phải hit và tăng **0** call.
Không áp đặt tổng hit chỉ bằng 1 vì cấu hình cache có thể cho hit khác hợp lệ.
Trace chỉ giữ tên step/tier, không chứa nội dung Solve/Analyze/Verify; không xuất
answer hay prompt trong manifest, kể cả hint. `cost_usd` và `latency_ms` giữ
`null`: thời gian xử lý in-process không phải latency provider/benchmark, và
cache hit không chứng minh giá provider bằng 0.

Đây là rehearsal tự động tuần 6, không phải video quay UI hay đánh giá chất lượng
lời giải/gợi ý thật. Cần video, badge/trace trực quan, so sánh và kiểm chất lượng
demo thật riêng. Tái sử dụng helper AP041 nguyên trạng; không tự nghiệm thu,
sửa chữa hay đóng AP041, AP029 hoặc AP098.
