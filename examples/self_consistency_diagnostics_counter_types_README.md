# AP544 — hợp đồng metadata diagnostics (offline)

`analyze_self_consistency_trace` và wrapper bảng pandas từ chối đầu vào không phải
Mapping bằng `ValueError` trước khi đọc trace. `calls_count` phải là Integral dương
(kể cả NumPy integer), không nhận Python/NumPy bool, float nguyên hoặc array.
`final_tier` và từng phần tử `tiers_invoked` phải là Python string thuần;
`tiers_invoked` phải là list. String subclass tùy biến không thuộc hợp đồng.
Container list được so theo độ dài/phần tử đã kiểm kiểu, không gọi equality của list.

Sai kiểu/miền có lỗi ghi tên trường; đúng kiểu nhưng lệch trace có lỗi
`result counters/path do not match trace`. Trace tier cũng được kiểm kiểu trước so sánh.
Không đổi producer, k/min_votes, voting, response_error hoặc Pro fallback.

Kiểm cục bộ:

```bash
.venv/bin/python -m pytest tests/test_self_consistency_diagnostics_counter_types.py tests/test_self_consistency_diagnostics.py
```

Fixture synthetic chạy producer thật nhưng generator mock, không gọi model API.
Đề xuất đóng phần đối soát metadata offline của tuần 4 Cách A và latency cộng dồn
sau review độc lập; không tick kết quả val hoặc chứng nhận correctness toán học.
Latency/cost vẫn chỉ là metadata synthetic; usage, giá thực và correctness: unknown.
