# GET /stats: đối soát kế toán offline (AP105)

Chạy từ thư mục gốc, không cần key, server hay model:

```bash
.venv/bin/python -m examples.proxy_stats_offline
.venv/bin/python -m pytest tests/test_proxy_stats_example.py tests/test_proxy_app.py tests/test_proxy_store_validation.py
```

[Ví dụ](proxy_stats_offline.py) ghi telemetry synthetic trực tiếp vào
`RequestStore(":memory:")`, gọi app factory hiện hành bằng TestClient in-process,
đối chiếu **mọi trường JSON** với ledger tính tay và in ledger/expected/actual.
Không gửi chat completion; không chạy router, cache lookup, inference hay DB job.
Store riêng từng fixture được đóng khi thoát context. Import không tạo app/DB.
Test chặn socket/DNS, bind/listen, DB ngoài `:memory:` và khởi tạo pipeline.

## Ledger đầy đủ

| Dòng | Tầng | Cache hit | Cost giả định (USD) | Latency (ms) |
|---|---|---|---|---|
| 1 | local | không | 0 | 0 |
| 2 | flash | không | 0.01 | 10 |
| 3 | pro | không | 0.03 | 20 |
| 4 | local | có | 0 | 30 |
| 5 | flash | có | 0.02 | 40 |
| 6 | pro | không | 0.04 | 50 |

Dòng 6 có error synthetic nhưng vẫn nằm trong mẫu số theo contract store.
Cost của cache hit là telemetry được cung cấp, không mặc định cache luôn miễn phí.

- Tổng **6**, mỗi tầng **2/6 = 33.333…%**, kể cả cache hit và error.
- Cache hit **2/6 = 0.333…**, là tỷ lệ 0–1, không phải phần trăm 0–100.
- Cost known = total = **0.10 USD**, unknown rows = **0**. Số 0 là phép đo có thật
  trong ledger synthetic, không phải cách thay thế unknown.
- Latency sorted `[0, 10, 20, 30, 40, 50]`. Contract dùng NumPy percentile mặc định
  (linear): vị trí `(n-1)*q`, p50 = **25**, p95 = `40 + 0.75*10` = **47.5 ms**.
- Baseline luôn Pro giả định **0.05 USD/request**, nhân **tất cả 6 request**:
  0.30 USD; estimated savings = 0.30 − 0.10 = **0.20 USD**, tức **66.666…%**.

## Missing và điều kiện savings

Fixture `missing` thay cost và latency dòng 6 bằng `None` (JSON `null`):
counts, tier percentages và cache denominator vẫn là 6; known cost = **0.06 USD**,
unknown cost requests = **1**, **total cost và cả hai savings đều null**.
Không lấy partial sum 0.06 để tuyên bố savings 80%. Latency chỉ có 5 số đo hợp lệ,
kể cả zero: `[0,10,20,30,40]`, p50 = **20**, p95 = `30 + 0.8*10` = **38 ms**.

- `no_baseline`: đủ cost nhưng baseline null ⇒ cả hai savings null.
- `zero_baseline`: baseline hợp lệ bằng zero ⇒ savings USD = **−0.10**, phần trăm
  null vì không thể chia zero (không đổi contract hiện hành).
- `empty`: 0 requests/hits/counts/unknown rows; percentages, hit rate, costs,
  percentiles và savings đều null. Không coi tập rỗng là chi phí đã đo bằng 0.

Float được so với tolerance 1e-12; key, integer và null được đối chiếu nghiêm ngặt.
CLI dùng strict JSON (`allow_nan=False`), không phát NaN/Infinity.

**Savings chỉ là ước tính theo baseline giả định, không phải hóa đơn hay bằng
chứng benchmark thật.** Không xác minh giá provider, độ đúng router/cache hay
latency thực tế. Ví dụ chỉ bổ sung bằng chứng offline cho week06 mục GET /stats
và khả năng tái tạo; không thay đổi hợp đồng stats hay nghiệm thu production.
