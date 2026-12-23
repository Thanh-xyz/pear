# Rà an toàn nội dung bản xem HTML offline (AP402)

Bộ kiểm thử ở [`tests/test_offline_report_content_safety.py`](../tests/test_offline_report_content_safety.py)
dùng payload tổng hợp thay cho gọi model. Ví dụ prompt/trace không tin cậy:

````text
# Tiếng Việt <script>alert("prompt")</script>
Prompt: <img src="https://model.invalid/pixel.png" onerror="alert(1)">
| Prompt | Trace |
| --- | --- |
| <iframe src="https://model.invalid/frame"></iframe> | $E=mc^2$ |
```html
<a href="javascript:alert(1)">mở</a>
```
![Ảnh " onerror="alert(1)](local.png)
````

Ảnh `local.png` trong test là PNG 1 pixel tạo dưới `tmp_path`; không cần asset
thật hay máy chủ. Các payload script, onerror, iframe, object, embed, URL
javascript và ảnh HTTP/URL dạng `//` được đưa qua heading, prose, header/cell
bảng, fenced code và alt của ảnh local. Test còn kiểm URL Markdown bị từ chối.

`HTMLParser` thu thập tag/attribute và text riêng trong `main`, xác nhận payload
vẫn còn nguyên sau giải mã HTML entity, có biểu diễn escaped trong source HTML,
và alt giữ nguyên dấu nháy/tiếng Việt/công thức. Không chỉ kiểm payload bị xóa.
Chỉ chấp nhận href mục lục nội bộ hợp lệ và src data URI raster base64;
không chấp nhận script/iframe/object/embed, event handler, srcdoc/srcset hay
URL mạng/javascript chủ động. Negative controls kiểm chính oracle phát hiện
được markup chủ động; chặn DNS/socket/HTTP stdlib bằng monkeypatch trong test.

Chạy từ gốc repo, không gọi API, không cần credential:

```bash
.venv/bin/python -m pytest tests/test_offline_report_content_safety.py tests/test_render_offline_report.py tests/test_offline_report_image_budget.py
git diff --check
```

Input, asset, output của test mới đều ở `tmp_path`; không ghi đè
`report/draft.md` hoặc artifact công bố. Renderer không được sửa trong task này.
Đây là bằng chứng hỗ trợ rà bản xem báo cáo **offline tuần 8**, nhất là nội dung
prompt/trace phụ lục tuần 7. Không phải chứng nhận sanitizer tổng quát hay thử
thực thi trên browser; không chứng nhận decode ảnh hoặc layout. **Chưa xuất PDF,
chưa kiểm trực quan hình/bảng/mục lục/trích dẫn và chưa hoàn tất checklist báo cáo.**
