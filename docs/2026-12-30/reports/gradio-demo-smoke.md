# Smoke demo Gradio thật (30/12/2026)

`proxy.app:create_app` (127.0.0.1:8000, chưa cấu hình router) + `demo.app` (7860, gradio 6.34.0), thao tác trên Chrome.

| Tab | Quan sát |
|---|---|
| Gia sư Toán | nhập câu, chọn full/hint và auto/local/flash/pro; local trả "Đáp án: 96", badge tầng, cost 0, latency 8688 ms, accordion trace 1 bước |
| So sánh | lần đầu **lỗi** do demo chờ tối đa 120 s; thêm `DEMO_TIMEOUT_S` (đặt 900) thì hiện đủ hai cột và dòng chênh lệch (Auto là cache hit) |
| Thống kê | 5 request, local 1 / pro 4, cost mô hình hoá 0,0017 USD, p50 60,5 s, p95 169 s, cache hit 1 |

Giới hạn: mode `hint` chưa bấm chạy; chưa cấu hình router nên `auto` = luôn Pro; khi proxy timeout giao diện không hiện thông báo lỗi rõ (cần sửa trước khi trình bày); latency gồm chờ rpm 1. Test `tests/test_demo_app.py`: 61 pass.
