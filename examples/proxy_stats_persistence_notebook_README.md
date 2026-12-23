# AP697 — notebook persistence `/stats` (OFFLINE)

Bằng chứng OFFLINE bổ sung cho [week06, ô `/stats` dòng 34](../docs/templates/weeks/week06.md):
`docs/templates/weeks/week06.md:34`. Không tick toàn ô bằng synthetic evidence.
Notebook đáp ứng Restart & Run All trong `docs/templates/weeks/week08.md:33`.
AP124 giữ ownership test persistence production; AP697 thêm walkthrough và regression
trên **HTML output được thực thi**, không sao chép bộ test persistence AP124.

Từ repo root:

```bash
.venv/bin/python -m pytest tests/test_proxy_stats_persistence_notebook.py tests/test_proxy_stats_reopen.py -q
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/proxy_stats_persistence_offline.ipynb --inplace --ExecutePreprocessor.timeout=180
git diff --check
```

Mở [notebook có output lưu](../notebooks/proxy_stats_persistence_offline.ipynb), chọn
Restart Kernel & Run All. Module [view](../notebooks/proxy_stats_persistence_view.py)
import `RequestStore` và `create_app`; không định nghĩa lại production accounting.
Oracle riêng từ ledger synthetic dùng nội suy tuyến tính thủ công, không dùng
`get_stats` hoặc NumPy để tính kỳ vọng. SHA256 của ledger và append được in ra;
không có randomness, seed không áp dụng. Mẫu synthetic mặc định `not_reviewed`.

Năm ledger (rỗng, 0 thực, toàn unknown, mixed, đầy đủ), mỗi ledger có bốn checkpoint:
trước đóng → mở lại → append một cache hit local → mở lại lần hai.
Bảng metrics có 20 dòng, tier có 60 dòng, ledger cuối có 13 dòng synthetic.
Snapshot toàn hàng SQLite được so sánh để bảo vệ dữ liệu cũ; append có ID mới
và chỉ xuất hiện một lần. Hai GET `/stats` tại mỗi checkpoint không làm tăng count.
Mọi DB nằm trong `TemporaryDirectory`, mọi RequestStore/client/SQL reader được đóng;
ASGI in-process không mở server, không DB thật, không model/API/live.

`NULL` khác 0; known subtotal khác total unknown. Mẫu số tier/cache là toàn bộ
request; mẫu số latency là số latency đã biết (cột riêng). Cost USD, latency ms,
tier share và savings theo phần trăm; baseline 1 USD/request chỉ là synthetic,
không phải giá model. Khi không có cost đã biết thì subtotal vẫn NULL.

Giới hạn: không kiểm crash/power-loss, concurrency, migration, throughput,
latency/billing thực hay chất lượng routing. Không thay AP689 SDK walkthrough,
AP690 cold/warm benchmark hoặc nghiệm thu production tổng thể.
