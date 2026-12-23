# Kiểm lịch slide offline (AP254)

Từ gốc repo: `.venv/bin/python scripts/check_slide_timing.py`
hoặc truyền một đường dẫn Markdown làm đối số vị trí.
Test: `.venv/bin/python -m pytest tests/test_slide_timing.py`.

CLI chỉ đọc UTF-8, in JSON cùng SHA-256 đầu vào; exit 0 khi
`PASS_PLANNED_TIMING`, exit 1 khi dữ liệu không đọc được hoặc có lỗi.
`errors` gồm mã lỗi và dòng nguồn khi xác định được. Không gọi mạng/API.

Định dạng hỗ trợ có chủ ý giới hạn: một khai báo `16 slide · 15 phút`
(các số được đọc, không hard-code), trước đúng một mục cấp 2
`Phân bổ thời gian`. Mục này chứa một bảng sáu cột với header như
`report/slides_outline.md`, separator Markdown và các hàng slide,
kết thúc bằng hàng có tên `Tổng`, ID trống, duration mm:ss và `900 giây`
ở cột đồng hồ. Có thể bọc ô bằng **bold** hoặc backtick.
Fenced code bị bỏ qua; nội dung khác trong mục bảng bị báo lỗi thay vì bỏ qua.
Các thay đổi định dạng ngoài hợp đồng cần cập nhật parser/test; không đoán ngầm.

Validator kiểm 15–18 hàng slide, ID duy nhất và liên tiếp theo thứ tự từ 1,
duration mm:ss dương (giây 00–59), khoảng đồng hồ dương có end-start bằng
duration, bắt đầu 00:00, không gap/overlap, tổng từng hàng khớp cả hai
biểu diễn dòng tổng và ngân sách phút khai báo. Số slide cũng đối chiếu
khai báo. Tổng không được tính là slide. Ngân sách đọc từ khai báo, không
lấy số 900 làm lối tắt. Khoảng đồng hồ nhận dấu en dash, em dash hoặc `-`.

**Giới hạn:** chỉ kiểm lịch kế hoạch, không đo tốc độ nói, không xác nhận
đã tập nói hai lần, không chứng nhận slide thành phẩm, video/demo hoạt động
hay số liệu held-out. Không kiểm citation hoặc tính đúng nội dung trình bày.
Không sửa outline/templates. Coordinator chỉ đóng phần kiểm cơ học lịch;
các ô tập nói thực tế và slide thành phẩm vẫn chờ bằng chứng riêng.
