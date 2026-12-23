# Rà/in thử báo cáo offline

Từ thư mục gốc repo, dùng Python của repo (không cần cài thêm thư viện):

```bash
mkdir -p data/processed/autopilot/20261222-sol2/artifacts/AP345
.venv/bin/python scripts/render_offline_report.py \
  --input report/draft.md \
  --output data/processed/autopilot/20261222-sol2/artifacts/AP345/draft-preview.html \
  --asset-root report
.venv/bin/python -m pytest tests/test_render_offline_report.py
.venv/bin/python -m py_compile scripts/render_offline_report.py
```

Output phải là đường dẫn `.html` mới, thư mục cha đã tồn tại; renderer từ chối
ghi đè mọi file có sẵn. Khi tái tạo, chọn tên output mới. Input/draft, results và
templates chỉ được đọc, không sửa. Không gọi mạng, API hoặc pipeline.

Mở HTML bằng trình duyệt ở chế độ offline để rà mục lục nội bộ, bảng, cảnh báo
và ảnh; có CSS A4 để in thử. Đây **chỉ là HTML chuẩn bị rà bản in week08 dòng 42**,
không phải PDF cuối, không đánh dấu đã xuất PDF, kiểm hình trực quan hay nghiệm thu.
Không điền hay suy diễn số liệu: giữ PENDING_VAL_RESULT/PENDING_TEST_RESULT và
nhãn synthetic/diagnostic từ bản nháp.

## Phạm vi và giới hạn

- Có heading ATX, bảng pipe, fenced code; cú pháp khác (kể cả nhấn mạnh, danh
  sách, công thức, Mermaid và trích dẫn) giữ dạng văn bản đã escape. URL tài liệu
  tham khảo giữ dạng chữ, không biến thành tài nguyên mạng hoặc link ngoài.
- Hình Markdown `![caption](relative/path.png)` được nhúng data URI. Đường dẫn
  tính từ thư mục input và phải nằm trong `--asset-root`, kể cả sau khi resolve
  symlink và percent decoding. Chọn asset root hẹp, chỉ chứa hình được phép chia sẻ.
- Chỉ nhận PNG/JPEG/GIF/WebP nhận diện bằng magic bytes, tối đa 10 MiB mỗi ảnh;
  không giải mã/kiểm chất lượng hình. Không hỗ trợ SVG, HTML img, URL mạng,
  data URI từ input, tên đường dẫn có khoảng trắng/ngoặc hoặc title Markdown.
  Ảnh thiếu/ngoài root/không hợp lệ có cảnh báo tại chỗ, không âm thầm bỏ đi.
- Tổng payload base64 ảnh nhúng mặc định tối đa 32 MiB mỗi lần render (ảnh lặp
  tính mỗi lần xuất); dùng `--max-total-image-bytes N` để chỉnh, 0 để tắt nhúng.
  Vượt ngân sách giữ cảnh báo escaped cùng alt/target. Không giới hạn văn bản HTML.
  Xem [hợp đồng và test ngân sách ảnh](offline_report_image_budget_README.md).
- HTML/script từ Markdown được escape; CSP chặn script, mạng, frame và form;
  CSS inline và font hệ thống, không CDN. Không chạy Mermaid/MathJax.
- Caption/alt và đường dẫn gốc hiện cạnh ảnh để đối chiếu. HTML không tạo bảng
  số liệu mới, không xác minh nguồn trích dẫn, metric hoặc nội dung báo cáo.
- Cần người rà trực quan bảng rộng, ngắt trang, hình, công thức và trích dẫn;
  PDF và số trang/mục lục PDF vẫn chưa thực hiện. Không coi test pass là đã rà mắt.

## Đính chính kiểm chứng AP385

Bộ `tests/test_offline_report_image_budget.py` có **21 trường hợp**, không phải
23 như prose trong report AP385 ban đầu. Tổng ba bộ kiểm renderer/budget/provenance
là **75 passed**; đây là kiểm thử offline, không phải nghiệm thu PDF.
Đối chiếu phạm vi và attribution xem
[đính chính AP6003](../data/processed/autopilot/20261222-sol2/artifacts/AP6003/report.md).
