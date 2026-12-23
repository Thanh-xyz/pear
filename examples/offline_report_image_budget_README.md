# Ngân sách ảnh cho bản rà báo cáo offline — AP385

Đây là bước chuẩn bị rà bản báo cáo offline **week08:42**, không thay thế xuất,
rà hình trực quan hoặc nghiệm thu PDF. Không tái tạo kết quả thật hay sửa sidecar.

## Hợp đồng

`render_report(..., max_total_image_bytes=32 * 1024 * 1024)` giới hạn tổng
**byte ASCII của payload base64 xuất thực tế**. Không tính tiền tố
`data:image/...;base64,`, thuộc tính, nhãn, CSS hoặc văn bản HTML. Vì vậy đây là
giới hạn ảnh nhúng, không phải giới hạn toàn bộ kích thước HTML. Payload base64
của ảnh n byte là `4 * ((n + 2) // 3)` byte, không phải n byte ảnh nguồn.

- Chỉ nhận built-in `int` không âm; âm, bool, float, chuỗi, None gây `ValueError`
  trước khi render/đọc ảnh. Giá trị 0 tắt nhúng ảnh nhưng vẫn giữ cảnh báo.
- Mỗi lần render có ngân sách độc lập, cùng input/asset/config cho cùng HTML.
- Xét theo thứ tự xuất trong tài liệu (gồm ảnh trong bảng). Ảnh lặp xuất payload
  lặp nên tính mỗi lần; không dedup, không tính hình dạng chữ trong heading/code.
- Bằng giới hạn được nhúng; vượt một byte bị bỏ qua và không trừ ngân sách.
  Ảnh nhỏ hơn xuất hiện sau vẫn có thể vừa phần còn lại.
- Cảnh báo tại vị trí ảnh giữ alt/target gốc đã escape; không im lặng bỏ ảnh.
- Giữ giới hạn 10 MiB ảnh nguồn/file, kiểm root/symlink, cấm URL mạng và SVG.
  Không giải mã raster hay chứng nhận ảnh hiển thị đúng; không gọi mạng/API.

CLI thêm `--max-total-image-bytes N` (mặc định 33554432). Ví dụ render nguồn
synthetic do bạn tạo, output phải mới và thư mục cha đã tồn tại:

```bash
.venv/bin/python scripts/render_offline_report.py \
  --input /path/to/synthetic.md --asset-root /path/to/assets \
  --output /path/to/new-preview.html --max-total-image-bytes 1048576
.venv/bin/python -m pytest tests/test_offline_report_image_budget.py tests/test_render_offline_report.py tests/test_offline_preview_provenance.py -q
```

Test dùng ảnh fixture trong tmp_path, kiểm ranh giới chính xác, ảnh lặp, escaping,
ngữ cảnh bảng/code, cấu hình, budget độc lập và asset bị chặn. Test hồi quy hiện có
đọc draft thật nhưng chỉ ghi HTML vào tmp_path, không thay draft hoặc ảnh thật.
