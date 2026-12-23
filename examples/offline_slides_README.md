# Bản xem slide HTML offline

Từ thư mục gốc repo, dùng Python của repo (chỉ thư viện chuẩn, không gọi API):

```bash
.venv/bin/python scripts/render_offline_slides.py --outline report/slides_outline.md --output data/processed/autopilot/20261222-sol2/artifacts/AP331/slides.html
```

Mở file HTML đầu ra trực tiếp bằng trình duyệt (`file://`). File tự chứa CSS,
không cần server, JavaScript, CDN, font mạng hoặc gói Markdown. Mục lục và nút
Trước/Sau dùng anchor nội bộ; ghi chú người nói nằm trong ô đóng/mở riêng,
không nằm trong khối nội dung slide. Chỉ dẫn trực quan cũng được gắn nhãn
riêng: đó là yêu cầu dựng hình, không phải hình/kết quả đã được tạo.
Style in cơ bản chia trang theo slide, ẩn ghi chú và chỉ dẫn; chưa kiểm in thực tế.

## Phạm vi và giới hạn

- Chỉ nhận đúng 16 heading `### Slide N — ...` theo thứ tự 1–16, với ba nhãn
  Nội dung trên slide, Trực quan/Biểu đồ và Ghi chú người nói của outline hiện tại.
  Sai cấu trúc thì báo lỗi trước khi ghi output. Không ghi đè chính outline đầu vào.
- Giữ nguyên tiếng Việt, ký hiệu toán, diagnostic `train419`/`train438`, mẫu số,
  `PENDING_VAL_RESULT`/`PENDING_TEST_RESULT`, cảnh báo chưa đo và `unknown`.
  Không suy diễn, tính lại hoặc bổ sung metric.
- Markdown được giữ dạng văn bản literal có xuống dòng; bảng pipe đơn giản
  thành bảng HTML. Không hỗ trợ pipe escape trong ô, Markdown đầy đủ,
  công thức typeset, Mermaid, nhúng ảnh hay mở liên kết tài liệu.
  Tất cả HTML từ nguồn đều được escape; đường dẫn và URL chỉ hiển thị như chữ,
  không trở thành tài nguyên tải thêm.
- Ngữ cảnh trước slide 1 (gồm lịch thời gian/cảnh báo) nằm trong ô riêng.
  Phần dự phòng demo và câu hỏi phản biện sau slide 16 không được nhập thành
  slide/ghi chú mới; tiếp tục đọc chúng trong outline nguồn.
- Đây chỉ là renderer/view offline để chuẩn bị slide, **không** phải PPTX/PDF,
  không xác nhận hoàn thành slide nộp bài, rehearsal hoặc nghiệm thu trình chiếu.
  Chưa chạy browser, xuất PDF, đo timing thực hoặc gọi model/live API.

Kiểm thử local: `.venv/bin/python -m pytest tests/test_render_offline_slides.py`.
