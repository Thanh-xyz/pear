# AP702 — rehearsal cấu trúc slide offline

[Notebook](../notebooks/slide_structure_rehearsal_offline.ipynb) gọi trực tiếp
`scripts.check_offline_slide_accessibility.check_html`; không chép quy tắc audit,
không đổi checker production, không di chuyển bundle hoặc đối soát metric.

## Run All từ kernel sạch

Từ repo root, chọn kernel của `.venv`, Restart Kernel rồi Run All; hoặc:

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/slide_structure_rehearsal_offline.ipynb --inplace --ExecutePreprocessor.timeout=180
.venv/bin/python -m pytest tests/test_slide_structure_rehearsal_notebook.py tests/test_offline_slide_accessibility.py -q
```

Control HTML tự chứa có 2 slide, 0 findings trong phạm vi cấu trúc. Năm
mutation độc lập (mỗi mutation bắt đầu lại từ control) lần lượt gây ID trùng,
fragment thiếu đích, navigation thiếu tên, thiếu print rule và nội dung ẩn.
Oracle viết tay trong [view](../notebooks/slide_structure_rehearsal_view.py)
ghi verdict và từng tuple code/slide_id/line 1-based; không sinh từ checker.
Mẫu số bảng là 6 tài liệu tổng hợp × 2 slide; findings không phải số slide lỗi.
`slide_id = null` là lỗi cấp tài liệu. Bảng manual checks giữ `not_reviewed`.
Không có biểu đồ; các bảng đối soát và JSON lưu trong output thực.
HTML chỉ hiển thị dưới dạng text escaped trong `pre`, không iframe, fetch hay JS.

## Áp dụng sau này cho slide thật

Chỉ khi có đường dẫn HTML đã chọn rõ, chạy riêng:

```bash
.venv/bin/python scripts/check_offline_slide_accessibility.py path/to/real-slides.html
```

Hoặc đọc UTF-8 rồi gọi `check_html(text)` và xem nguyên payload findings cùng
manual_checks; **không** áp oracle fixture 2 slide lên tài liệu thật. CLI exit
0 là không có findings trong phạm vi, 1 là WARN, 2 là lỗi đọc/CLI. Xem
[giới hạn checker](offline_slide_accessibility_README.md).

PASS chỉ là cấu trúc đã triển khai: không chứng nhận WCAG, CSS rendering,
in đúng trang hoặc thời lượng thuyết trình. Cần kiểm bàn phím/focus, đọc no-JS,
print preview, accessibility và tập nói bấm giờ riêng. Không khẳng định đã
kiểm toàn bộ slide/report của repo; không đóng slide, PDF, video hoặc diễn tập.
