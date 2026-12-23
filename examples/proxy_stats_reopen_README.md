# AP124 — bằng chứng persistence của `/stats` (offline)

Chạy từ thư mục gốc repo:

```bash
.venv/bin/python -m pytest tests/test_proxy_stats_reopen.py
git diff --check
```

Đây là bằng chứng bổ sung cho phần persistence của `docs/templates/weeks/week06.md:34`,
không thay thế AP105 (đối soát HTTP với SQLite in-memory). Không sửa production,
không gọi model/provider, không chạy server/live và không mở cổng HTTP.

Test dùng SQLite **file trong pytest `tmp_path`** và `TestClient` ASGI in-process:

1. Ghi ledger synthetic, đọc `/stats`, đóng RequestStore thứ nhất.
2. Mở instance mới trên cùng file, đối chiếu toàn bộ response với oracle fixture
   tính tay độc lập (không import AP105 hay dùng NumPy để tạo kỳ vọng).
3. Append một local cache hit có cost đo được bằng 0 và latency 50 ms; kiểm ID
   tăng, dữ liệu cũ không thay đổi, thống kê cập nhật ngay.
4. Đóng/mở lần nữa và đối chiếu thống kê cùng dữ liệu đã append.

Năm ledger: rỗng, số 0 thực, toàn unknown, hỗn hợp known/unknown, đầy đủ.
Đối chiếu tổng request, tier counts/percentages, cache hits/rate, known/total cost,
unknown cost requests, p50/p95 (nội suy tuyến tính trên latency đã biết) và savings.
Baseline synthetic cố định 1 USD/request chỉ để kiểm toán học, **không phải giá model**.
Unknown cost giữ `null` cho total/savings dù known subtotal bằng 0; phiên rỗng không
được coi là tổng chi phí đo đầy đủ bằng 0. Latency unknown không được thay bằng 0.

Coverage cost được kiểm qua HTTP và SQL; coverage latency kiểm bằng SQL `COUNT`
vì schema `/stats` hiện không có trường coverage latency. So sánh nguyên các hàng
trước/sau reopen cũng bảo vệ phân biệt SQL NULL và số 0. GET lặp lại không tăng log.

Fixture chặn tạo socket IPv4/IPv6 và DNS; Unix socketpair nội bộ event loop vẫn được
phép. Mọi `sqlite3.connect` phải nằm trong `tmp_path`, và mọi connection được audit
đã đóng ở teardown. Test thứ sáu chủ động ném lỗi trong cả hai context manager để
kiểm đường cleanup và khả năng đọc lại telemetry đã commit.

Giới hạn: không kiểm crash/power loss, process đồng thời, migration schema, throughput,
HTTP qua socket thật, latency/billing thực tế hoặc tính đúng của quyết định routing.
