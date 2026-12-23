# AP490 — notebook fault injection HTTP offline

Mở `notebooks/proxy_fault_matrix_offline.ipynb` bằng kernel của `.venv`, Restart
Kernel → Run All, từ root repo hoặc `notebooks/`. Không cần key, SDK, localhost
hay server. Notebook tái sử dụng `CASES`, `offline_guard`, `run_case` công khai
của [AP112](proxy_fault_matrix_README.md); app/SQLite memory/lifespan và HTTPX
ASGITransport đều do helper hiện có quản lý. Không sao chép quy tắc audit.

Chạy kiểm chứng từ root:

```sh
.venv/bin/python -m pytest tests/test_proxy_fault_matrix_notebook.py
git diff --check
```

Test khởi động kernel sạch, bỏ output cũ, đối chiếu cả kết quả chạy mới và saved
output với helper hiện tại; kiểm filter 6 ca, biểu đồ, không lỗi cell, không
lưu marker riêng tư, cấm mạng/DNS/bind/listen/default provider và khôi phục guard.
Notebook lưu provenance SHA-256 helper + production modules, phiên bản
HTTPX/FastAPI/Starlette/Pydantic. Fixture xác định, không lấy mẫu ngẫu nhiên
(seed null), review mặc định `not_reviewed`.

## Cách đọc và công bố

- Bảng tách HTTP/envelope quan sát với `violations` và `unresolved` của helper;
  không biến characterization/test pass thành nghiệm thu an toàn endpoint.
- Biểu đồ đếm ca theo HTTP status, trục count từ 0, mẫu số 6 ca synthetic,
  không phải tỷ lệ lỗi production hoặc benchmark.
- Đổi `selected_case` thành một tên trong `CASES` rồi chạy lại cell filter;
  None hiển thị cả 6. Không gọi HTTP lại. JSON chỉ là quan sát đã được helper
  làm sạch; không có raw response, exception, trace hay giá trị marker.
- `private_marker_present` là cờ an toàn, không phải nội dung công bố. Các
  dependency failure vẫn có thể trả completion 200; status/envelope chưa chốt.
- `/stats` đếm logged rows, kể cả lỗi; không suy attempted/succeeded/failed.
  Hai số sau và cost chưa biết giữ null. Health OK không chứng nhận recovery;
  cache tắt nên không chứng nhận cache isolation.

## Giới hạn phiên bản và nghiệm thu

Output phụ thuộc production hiện tại và dependency versions ghi trong notebook;
khi thay production phải Run All và review lại, không chỉnh kỳ vọng để che lỗi.
Notebook không sửa HTTP contract hoặc module proxy; chỉ bổ sung minh chứng
offline phục vụ week06 dòng 32 và hướng dẫn tái tạo dòng 60. Các mục OpenAI SDK,
curl/live, benchmark, xử lý lỗi và accounting production vẫn cần nghiệm thu
riêng. Không thay thế AP021/AP029 wiring, AP455 điều hướng hoặc validation demo.
