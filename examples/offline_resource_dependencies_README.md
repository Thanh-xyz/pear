# Cổng tài nguyên trình bày offline (AP519 / tuần 8)

Chạy từ repo, không cần API, browser hoặc socket:

```sh
.venv/bin/python scripts/check_offline_resource_dependencies.py --bundle-root /path/to/bundle --html slides.html report.html replay.html
```

Danh sách HTML bắt buộc tường minh, tương đối với root, không glob. JSON trên stdout
có file, line/column (1-based), dependency, kind, target và severity. Mã thoát:
`0` PASS trong tập cú pháp tĩnh được hỗ trợ; `1` FAIL (remote, ngoài root, thiếu,
symlink, lỗi đọc); `2` WARN cần review. Chỉ đóng cổng offline khi không có FAIL/WARN
chưa xử lý. Không sửa bundle hay manifest. Không sửa/chạy build renderer.

Kiểm img/srcset, script, stylesheet, iframe, media, CSS url()/@import trong style,
style attribute và stylesheet local đệ quy (có chặn vòng lặp). Local phải là regular
file tồn tại dưới root; mở theo directory descriptor, không theo symlink. Đường
absolute/file URI bị từ chối, URL query/fragment không thuộc tên file local.
Hyperlink a/area là `hyperlink` thông tin, không phải tài nguyên tự tải. `#fragment`
và data URI có dấu phẩy được phân loại riêng; không xác thực nội dung/MIME data URI.

## Giới hạn bắt buộc

Không phải HTML/CSS engine hoặc chứng nhận tự chứa tuyệt đối. CSS parser bảo thủ:
escape, image-set, var(), url/import không nhận diện, srcset phức tạp → WARN.
CSS data URI, script (kể cả inline), iframe/object/embed, base, event handlers và
meta refresh → WARN vì có tải động/đổi base/nội dung lồng chưa quét. Không quét
module graph, JavaScript fetch, SVG internals, iframe HTML, payload data URI hay
font cài sẵn. Attribute location là start tag, style attribute location xấp xỉ
start tag. Không crawl hyperlink. Không đọc credential hay dò thư mục tự động;
chỉ dùng bundle tin cậy đã làm sạch, không trỏ HTML/CSS vào file riêng tư.

CSS phân biệt comment thật với delimiter trong chuỗi; chuỗi thường như
`content:"url(https://paper.test/example)"` không là tài nguyên. Chỉ chuỗi trong
ngữ cảnh URL/import được kiểm; chuỗi/comment chưa kết thúc báo WARN. HTML giữ
attribute xuất hiện đầu theo ngữ nghĩa browser; mọi attribute trùng đều báo
`duplicate_attribute` WARN, kể cả src/href/srcset, không âm thầm lấy giá trị cuối.

Đây bổ sung cổng tự chứa static cho dự phòng mất mạng tuần 8, không thay checker
hash/path bundle, di chuyển, accessibility, kiểm thử trình duyệt mất mạng hay
video đã quay. Renderer hiện hành chỉ được gọi hàm thuần với fixture tổng hợp
trong tests; không dựng bộ trình bày thật. Coordinator cập nhật checklist tuần 8.
