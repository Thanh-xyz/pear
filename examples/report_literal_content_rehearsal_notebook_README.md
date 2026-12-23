# AP707 — rehearsal bảo toàn nội dung báo cáo (offline)

Mở [notebook](../notebooks/report_literal_content_rehearsal_offline.ipynb).
Logic ở [view dùng chung](../notebooks/report_literal_content_rehearsal_view.py)
gọi CLI renderer thật trên file synthetic trong thư mục tạm tự xoá; không đọc báo
cáo thật, prompt/trace người dùng, không gọi API, mở browser hay tải tài nguyên.
Oracle và ngữ cảnh được tái sử dụng từ suite content safety, không chép quy tắc.

## Phạm vi helper và bàn giao AP6084

Notebook và regression cùng phụ thuộc vào
`notebooks/report_literal_content_rehearsal_view.py`; đây là helper của AP707,
không phải thay đổi của task chạy song song. Brief AP6084 cấp tiền tố
`notebooks/`, bao gồm helper này. Khi coordinator đối soát queue/gate AP707,
cần liệt kê chính xác helper trên trong write_scope; tài liệu này không thay
đổi hay bỏ qua gate lịch sử. Các helper `cache_upsert_snapshot_view.py` (AP706)
và `chain_response_failure_matrix_view.py` (liên hệ AP704) không thuộc bản sửa
AP6084; không xoá hoặc sửa chúng để làm sạch shared working tree. Bằng chứng
kiểm lại và hash nằm trong artifact AP6084 của run `20261222-sol2`.

## Bằng chứng và cách chạy

```bash
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/report_literal_content_rehearsal_offline.ipynb --inplace
.venv/bin/python -m pytest tests/test_report_literal_content_rehearsal_notebook.py tests/test_offline_report_content_safety.py tests/test_offline_report_table_fidelity.py -q
git diff --check
```

Run All từ kernel sạch lưu seed 707 (fixture cố định, không lấy mẫu ngẫu nhiên),
hash fixture/renderer/oracle, bảng tổng hợp 6 ngữ cảnh và bảng 66 ca = 11 payload ×
6 ngữ cảnh. Mỗi ngữ cảnh có mẫu số 11 ca; đơn vị là ca kiểm, không phải người dùng
hay finding của dataset. Không có biểu đồ. Bảng chi tiết hiển thị payload gốc,
text DOM tĩnh quan sát, tag nội dung, kiểm tag/attribute và bảo toàn text.
Script, event handler, ảnh ngoài, tiếng Việt và LaTeX với `<`, `>`, `&`, pipe
được kiểm; pipe trong bảng dùng dạng escaped hợp lệ và được giữ nguyên.
Ảnh duy nhất được sinh là PNG fixture cục bộ trong context alt, nhúng data URI.
Output notebook chỉ hiển thị bảng pandas escape=True, không nhúng HTML báo cáo.
Mọi mẫu synthetic mặc định `not_reviewed` (không suy thành human review).

## Liên hệ tuần 7–8 và giới hạn

Đây là rehearsal phục vụ viết/rà nội dung đề và trace tuần 7, chuẩn bị xuất và
rà báo cáo tuần 8. Không tự đóng checklist đối chiếu metric, số liệu, hình hoặc
trích dẫn. Không sửa renderer/báo cáo thật. HTMLParser quan sát cấu trúc và
character data (xấp xỉ textContent), **không phải DOM sống trong trình duyệt**,
không chứng nhận bảo mật browser, CSS/layout, khả năng đọc hay công thức typeset.
Giữ công thức như text không phải xác nhận toán học đúng. Không thay kiểm PDF,
kiểm thủ công, citation/metric audit hoặc nghiệm thu report thật.
