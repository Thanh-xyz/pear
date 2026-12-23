# AP330 — percentile của request gộp, không phải trung bình percentile batch

## Chạy offline

```bash
.venv/bin/python -m examples.proxy_pooled_percentiles_offline
.venv/bin/python -m pytest tests/test_proxy_pooled_percentiles_offline.py
```

CLI chỉ tạo SQLite trong thư mục tạm tự xoá; test giới hạn mọi SQLite vào
`tmp_path`, chặn socket/DNS và kiểm connection đã đóng. Không inference,
không đọc credential, không mở ledger collection. Import không tạo database.

## Phản ví dụ (ms synthetic)

| Batch | Latency | Số request | p50 | p95 |
|---|---|---:|---:|---:|
| A | 10, 20, 1000 | 3 | 20 | 902 |
| B | tám giá trị 30, 60, 2000 | 10 | 30 | 1127 |
| Gộp từng request | toàn bộ 13 giá trị | 13 | 30 | 1400 |

Trung bình p50 hai batch là 25, theo số request là 360/13 ≈ 27.6923:
cả hai khác p50 gộp 30. Trung bình p95 là 1014.5, theo số request
là 13976/13 ≈ 1075.0769: cả hai khác p95 gộp 1400. Vì vậy hai cách
lấy trung bình này không tái tạo percentile gộp nói chung (không có nghĩa
chúng không bao giờ trùng ngẫu nhiên).

Oracle độc lập sắp xếp quan sát, tính `r=(n-1)*p/100`, nội suy giữa
`floor(r)` và phần tử kế tiếp; không gọi NumPy. Với 13 quan sát, p95
có rank 11.4 (zero-based), nằm giữa 1000 và 2000 nên bằng 1400.
Test kiểm cả oracle lẫn giá trị cố định, percentile từng batch và hai
cách trung bình sai; đổi thứ tự/chia lại batch không đổi percentile gộp.

## Telemetry thiếu không là zero

Thêm hai `None` vào A và một `None` vào B: số request thành 5 và 11,
gộp 16, nhưng số latency quan sát vẫn 3 và 10, gộp 13. p50/p95 vẫn
30/1400. Nếu nhầm điền zero, p95 thành 1250. Toàn missing (2+5 request)
và database trống đều trả `null` cho cả hai percentile. Test riêng xác
nhận zero đo thật vẫn là quan sát: `[0, None, 10]` cho p50=5, p95=9.5.
Coverage được đọc bằng SQL `COUNT(*)` và `COUNT(latency_ms)`; không thêm
field vào `/stats`, không đổi schema/hợp đồng. Cost/usage không đo là null.

## Ánh xạ phạm vi week06

Theo ngữ cảnh coordinator trích từ `docs/templates/weeks/week06.md:34`,
ô `/stats` cần p50/p95: suite này bổ sung regression cho phép gộp per-request
trong `RequestStore.get_stats`, nguồn số liệu của `/stats`. Không kiểm lại
HTTP endpoint ở suite này (đã có suite stats riêng), không sửa production.
Đây không phải kết quả deployment hay số đo wall-clock benchmark ở dòng 52;
latency ở đây đều synthetic. Không suy kết quả này thành hoàn tất toàn tuần.
