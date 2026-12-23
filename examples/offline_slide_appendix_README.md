# Phụ lục slide HTML offline (AP420)

Renderer riêng để truy cập **nội dung đã có** sau slide 16 trong
`report/slides_outline.md`: runbook dự phòng demo, checklist trước buổi nói
và 10 câu hỏi phản biện/hướng trả lời. Không viết thêm nội dung AP365,
không sửa outline hoặc renderer trình chiếu 16 slide.

## Tạo và mở file

Từ thư mục gốc repo, không cần mạng hay API:

```bash
.venv/bin/python scripts/render_offline_slide_appendix.py --outline report/slides_outline.md --output data/processed/autopilot/20261222-sol2/artifacts/AP420/appendix.html
```

Mở file đầu ra trực tiếp bằng trình duyệt (`file://`, hoặc chọn Open File).
Mục lục anchor nội bộ dẫn tới hai mục chính, checklist và từng câu hỏi.
HTML tự chứa CSS, không JavaScript, CDN, font mạng hoặc tải URL từ nguồn.
URL, lệnh terminal, Markdown, bảng và ký hiệu toán hiển thị **literal**;
không nhấp chạy lệnh, tải ảnh, typeset LaTeX hay mở liên kết nguồn.
Văn bản HTML nguồn được escape; tiếng Việt, `synthetic`, `unknown`,
`modeled_non_billed` và placeholder được giữ nguyên, không tính metric mới.
Đây là bản truy cập nguyên văn, không xác minh lại các phát biểu trong nguồn.

## Cấu trúc và bảo vệ

- Yêu cầu 16 slide theo thứ tự và đủ ba nhãn phần của mỗi slide, sau đó đúng
  hai heading phụ lục hiện tại, một checklist và 10 câu hỏi đánh số 1–10.
  Thiếu, trùng, đảo thứ tự, heading lạ hoặc fence chưa đóng sẽ bị từ chối.
- Không đưa nội dung slide/ghi chú người nói vào phụ lục. Heading trong fence
  chỉ là văn bản; Markdown trong thân mục được giữ nguyên xuống dòng.
- Kiểm cấu trúc trước khi ghi; lỗi fixture không làm mất output cũ. Từ chối
  output cùng input, kể cả alias symlink/hardlink. Output hợp lệ được thay
  bằng file tạm cùng thư mục rồi rename atomic.
- Nếu outline đổi cấu trúc, cần review và cập nhật parser/test có chủ đích,
  không dùng fallback đoán ranh giới phụ lục.

Kiểm thử:

```bash
.venv/bin/python -m pytest tests/test_render_offline_slide_appendix.py
.venv/bin/python -m py_compile scripts/render_offline_slide_appendix.py
git diff --check
```

Chưa thay video dự phòng, PDF/PPTX, demo live hoặc rehearsal thật; không
chứng nhận hoàn thành các mốc đó. Chưa kiểm trình duyệt/máy chiếu hay in thực tế.
