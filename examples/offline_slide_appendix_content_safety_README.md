# AP428 — kiểm nội dung tĩnh của phụ lục slide offline

Chạy từ thư mục gốc, không cần browser, network hay server:

```bash
.venv/bin/python -m pytest tests/test_render_offline_slide_appendix.py tests/test_offline_slide_appendix_content_safety.py
git diff --check
```

Test mới dựng nguồn **synthetic**, đủ 16 slide với ba marker mỗi slide và
13 phần phụ lục đúng cấu trúc AP420. Không sửa outline hoặc renderer.
15 payload × 4 vị trí (demo, checklist, tiêu đề câu hỏi, thân câu trả lời)
kiểm script, event handler, iframe/srcdoc, SVG, object/embed, remote image,
stylesheet/CSS URL, meta refresh, form, Markdown image/link, javascript/data URL,
chuỗi đóng thẻ, HTML entity, Unicode và chuỗi giống lệnh/template.

`html.parser.HTMLParser` của thư viện chuẩn kiểm DOM tĩnh: danh sách element,
đóng thẻ và toàn bộ attribute phải giống template không payload; không có comment
chèn thêm, URL tài nguyên, event handler hay refresh do payload. Link thật chỉ là
fragment nội bộ trỏ tới ID tồn tại. Nội dung `pre`, heading và mục lục sau decode
phải bằng **chính xác** nội dung nguồn dự kiến, bao gồm entity literal và ký hiệu
toán. Vì so sánh đầy đủ từng phần, test bắt cả mất và nhân đôi nội dung.

6 trường hợp fenced block (backtick/tilde, độ dài và thụt đầu dòng khác nhau)
chứa heading giả, slide giả, marker và script phải vẫn nằm nguyên trong phần
phụ lục gốc, không thay ranh giới 13 phần.

## Giới hạn bằng chứng

Đây chỉ là kiểm **nội dung HTML tĩnh**, không phải chạy payload trong browser,
kiểm trực quan, accessibility, khả năng hiển thị trên thiết bị, hay chứng nhận
CSP hoạt động trong trình duyệt. Không thay thế video demo, slide nghiệm thu,
rehearsal hoặc đánh giá bảo mật toàn diện. Test cũ có đọc outline repo để kiểm
tính tương thích; test mới chỉ dùng nguồn synthetic. Kết quả và hash tại artifact
`data/processed/autopilot/20261222-sol2/artifacts/AP428/`.
