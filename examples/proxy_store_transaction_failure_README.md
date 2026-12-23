# RequestStore: regression rollback SQLite (AP373)

Chạy offline tại gốc repo:

```bash
.venv/bin/python -m pytest tests/test_proxy_store_transaction_failure.py tests/test_proxy_store_validation.py tests/test_proxy_stats_reopen.py tests/test_proxy_concurrent_stats_reconciliation.py
```

Test mới dùng SQLite file riêng trong `tmp_path`, không dùng database/job đang chạy,
không gọi model hoặc API. Sáu ca là tích của baseline rỗng/chi phí đã biết/chi phí
unknown và trigger `BEFORE`/`AFTER INSERT`.

Trigger chỉ chặn hash synthetic `must-rollback`, ghi thêm một row shadow rồi gọi
`RAISE(ABORT)`. Vì vậy lỗi `sqlite3.IntegrityError` xảy ra trong SQLite sau khi
public prevalidation đã qua; không mock `log_request`. Ca `AFTER` còn kiểm lỗi sau
khi row request đã được INSERT.

Sau lỗi, test kiểm lock có thể lấy lại với timeout, connection không còn transaction
mở, toàn bộ stats bằng baseline và cả connection hiện tại lẫn connection độc lập
không thấy row request/shadow. Kiểm `in_transaction` phân biệt rollback của context
manager với riêng statement rollback của SQLite `ABORT`.

Bỏ trigger, ghi thành công trên cùng instance; đối chiếu oracle request/tier/cache,
cost known/unknown, p50/p95 và savings. Sau đóng/mở lại, đối chiếu toàn bộ stats
và toàn bộ row đã commit. Không yêu cầu ID liên tục vì đó không phải public contract.

Không sửa production code, HTTP schema hoặc nghĩa telemetry unknown. Đây chỉ là
bằng chứng độ bền telemetry offline cho tiểu tiêu chí GET `/stats` week06; không
nghiệm thu proxy end-to-end thật, crash/power loss, disk-full, commit failure hoặc
multi-process contention. Test truy cập `_lock`/`_db` có chủ đích để kiểm transaction
và tránh deadlock vô hạn nếu có regression.
