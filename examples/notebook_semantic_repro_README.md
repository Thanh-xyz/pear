# AP248 — determinism ngữ nghĩa, offline

Chạy từ root repo với môi trường đã cài nbclient, nbformat và ipykernel:

```bash
.venv/bin/python -m pytest tests/test_notebook_semantic_repro_offline.py
```

Harness chỉ hỗ trợ notebook **74 và 75**. Pytest khởi động **hai kernel mới
cho mỗi notebook**, dùng Python đang chạy pytest, không dùng kernel hiện hành.
Mỗi lượt có cwd riêng dưới `tmp_path_factory`; notebook thực thi, semantic JSON,
PNG, kernel spec và artifact AP169 chỉ được ghi ở thư mục tạm ngoài repo.
Notebook gốc không sửa và được kiểm SHA-256 trước/sau. Nguồn evaluator được
truy cập qua symlink `eval` trong cwd tạm; không sao chép hay đọc dữ liệu thu
nhãn thật. Các fixture đều synthetic sẵn trong notebook. Socket kết nối ngoài
bị chặn trong kernel sau khi kênh Jupyter được thiết lập; đây không phải sandbox
an ninh tổng quát. Không gọi subprocess ứng dụng hay API model.

## Hợp đồng semantic explicit

* **74:** toàn bộ fixture và hash, reliability (cả bins/counts/ECE/Brier/MCE),
  metadata provenance; bốn DataFrame `frame`, `metrics_table`, `strata_table`,
  `aggregate_table`, giữ columns/index/thứ tự dòng và số chưa định dạng.
  Missing DataFrame chuyển thành JSON null, không chuyển thành zero.
* **75:** cả simulation/execution fixture, provenance, toàn bộ `result`
  (records, mismatch, unpaired, metrics/strata), `metric_rows`, `coverage_pct`.

So sánh JSON cấu trúc chính xác, không tolerance, không làm tròn hoặc xóa metric.
Test âm sửa cost/Brier thêm `1e-12` phải bị phát hiện ở cả hai notebook.
Không so `execution_count`, timestamp/run ID/đường dẫn tạm trong stream, metadata
runtime, HTML trình bày hoặc PNG bytes. Những trường này không nằm trong allowlist
semantic ngay từ đầu; không lọc bừa khóa latency/time/cost khỏi kết quả.
Vẫn fail nếu notebook có output error hoặc thực thi lỗi. So sánh hai lượt không
thay thế kiểm tính đúng của metric bằng oracle độc lập; các test notebook cũ vẫn
có trách nhiệm đó. Kiểm này không chứng nhận hình ảnh tương đương trực quan.

**Khác AP197:** checker bundle xác minh hash/toàn vẹn file đã có, còn AP248 thực
thi lại trong kernel sạch và so metric/bảng. Không suy ra notebook khác tái lập,
không xác nhận toàn repo chạy lại được, không nghiệm thu calibration thực hay
deployment latency; dữ liệu vẫn `not_reviewed`.
