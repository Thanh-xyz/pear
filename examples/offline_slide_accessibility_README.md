# Kiểm cấu trúc slide HTML offline (AP335)

Checker [Python chuẩn](../scripts/check_offline_slide_accessibility.py) chỉ đọc
HTML UTF-8, không mở browser, không fetch tài nguyên và không chạy JavaScript.
[Fixture độc lập và integration AP331](../tests/test_offline_slide_accessibility.py)
không lấy renderer làm chuẩn đúng cho checker.

```bash
.venv/bin/python scripts/render_offline_slides.py --output /tmp/opencode/slides-ap335.html
.venv/bin/python scripts/check_offline_slide_accessibility.py /tmp/opencode/slides-ap335.html
.venv/bin/python -m pytest tests/test_offline_slide_accessibility.py -q
```

CLI in JSON: verdict, slide_count, findings gồm code/line/slide_id (null nếu
thuộc tài liệu), và manual_checks. Exit 0: không phát hiện vấn đề trong phạm vi;
1: WARN có findings; 2: lỗi đọc/CLI. Không ghi lại HTML. Finding trên renderer
phải được báo để owner xử lý, không làm yếu checker để integration pass.

Slide được định nghĩa bằng token class `slide`. Kiểm ID (cả tài liệu), fragment
đích đã giải mã phần trăm, tên link điều hướng (text/aria-label/aria-labelledby/
img alt cơ bản), href/tabindex, lang và heading không rỗng. Kiểm stylesheet
print nội tuyến có quy tắc ngắt trang áp dụng slide; phát hiện hidden/style ẩn
và các quy tắc CSS có thể ẩn nội dung không cần JS. Speaker notes trong details
có thể đóng có chủ đích. Script, handler sự kiện, resource hoặc link không phải
fragment đều được báo để review, kể cả tài nguyên local chưa xác minh tồn tại.

## Giới hạn bắt buộc giữ

Đây là **structural check**, không phải browser/CSS/accessibility engine.
CSS chỉ hỗ trợ selector tag, class, ID, compound và descendant; @media print
chính xác được nhận diện, media khác được xem xét bảo thủ. Không tính cascade,
specificity, generated content, đầy đủ accessible-name hoặc mọi cách ẩn bằng
CSS. Selector ẩn ngoài subset cần manual review; có thể false positive/negative.
Có print stylesheet không chứng minh không cắt chữ/tràn bảng/đúng số trang.
PASS không chứng nhận WCAG, accessibility, đã in đúng hoặc đã tập nói.

## Kiểm thủ công còn lại (chưa được checker thực hiện)

1. Mở bản HTML qua file local, ngắt mạng và tắt JavaScript; đọc tất cả slide,
   ký hiệu toán, bảng và nội dung dài; kiểm không cần tải font/ảnh/script.
2. Chỉ dùng Tab/Shift+Tab/Enter để đi mục lục, Trước/Sau, về mục lục;
   kiểm thứ tự focus, focus nhìn rõ, đích fragment và không bị kẹt bàn phím.
3. Mở/đóng notes bằng bàn phím; kiểm nội dung chính không bị giấu theo notes.
4. Print preview khi vẫn offline/no-JS: kiểm từng trang, tỷ lệ giấy, cắt chữ,
   bảng, dấu tiếng Việt/toán, notes/nav ẩn đúng; kiểm PDF/bản in bằng mắt riêng.
5. Review accessibility bằng người/công cụ thích hợp; tập nói và bấm giờ riêng.

Đóng góp phần kiểm cấu trúc offline week08:15–28, **không** thay thiết kế/nộp
slide cuối, demo thực, review thị giác hoặc diễn tập thuyết trình (week08:46).
