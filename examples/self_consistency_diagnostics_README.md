# Self-consistency diagnostics offline (AP067)

Ánh xạ checklist theo brief: [week04:39](../docs/templates/weeks/week04.md#L39)
(Cách A, local k=3, temperature=0.7, ≥2 phiếu trùng rồi chuyển Flash nếu cần)
và [week04:44](../docs/templates/weeks/week04.md#L44) (latency cộng dồn).
**Chỉ hoàn tất phần diagnostics offline**, không đóng ô thực nghiệm validation.
Không API, gold/nhãn thật, đánh giá accuracy hay thay thuật toán cascade.

Chạy từ repo root:

```python
from src.routers.cascade import run_self_consistency_cascade
from eval.self_consistency_diagnostics import (
    analyze_self_consistency_trace, self_consistency_tier_table,
)

responses = iter(["1", "2", "3", "42", "42", "7"])
def fake_generator(**kwargs):
    return next(responses), {"latency_s": 0.5, "cost_usd": 0.01}

result = run_self_consistency_cascade(fake_generator, "synthetic q")
diagnostics = analyze_self_consistency_trace(result)
table = self_consistency_tier_table(result)
print(table.to_string(index=False))
assert diagnostics["final_tier"] == "flash"
assert diagnostics["calls_count"] == 6
assert diagnostics["latency_s"] == 3.0
```

`rows`/bảng pandas chỉ chứa tầng đã gọi: `calls_count`, `nonempty_votes`,
`vote_groups`, `max_votes`, `min_votes_met`, `consensus_answer`, `final_tier`,
`is_final_tier`, `accepted_by_consensus`, `pro_fallback` và `cumulative_calls_count`.
Đáp án dùng trực tiếp `_answer` và `majority_consensus` của cascade, không có
bộ chuẩn hóa khác; ràng buộc với helper nội bộ được bảo vệ bằng test tích hợp.
Pro có thể đạt consensus **hoặc** chỉ trả fallback đáp án cuối, kể cả null;
`acceptance_reason` phân biệt rõ hai trường hợp. Consensus không chứng minh đúng toán.

Mỗi tầng có `latency_s`, `cost_usd`, tổng phần đã biết `known_latency_s`,
`known_cost_usd` và số call chưa biết `unknown_latency_count`, `unknown_cost_count`.
Các cột `cumulative_*` cộng mọi call từ đầu đến hết tầng, không chỉ tầng cuối.
Thiếu/bất hợp lệ bất cứ call nào thì tổng tương ứng là `None` (JSON null),
vẫn giữ tổng phần đã biết và số call unknown; zero quan sát thật vẫn hợp lệ.
AP121: nếu tổng phần đã biết tràn thành giá trị không hữu hạn, analyzer và table
fail-closed bằng `ValueError` có tên trường (`latency_s` hoặc `cost_usd`). Kiểm tra
áp dụng cho tổng trong tầng và cộng dồn qua các tầng, kể cả khi một call khác
thiếu metadata; không đổi overflow thành zero hay null. Tổng hợp lệ vẫn serialize
được bằng `json.dumps(..., allow_nan=False)`, không sửa trace đầu vào. Hợp đồng
này chỉ thuộc diagnostics offline, không thay telemetry runtime của cascade.
Bảng giữ dtype object để None không biến thành zero/NaN. Metadata giả không phải
latency mạng đo thật, giá đã xác minh hoặc hóa đơn; không ước tính call song song.

Với cấu hình khác mặc định, phải truyền **cùng k/min_votes của lần sinh** cho
analyzer và table vì output hiện tại chưa lưu cấu hình đó. Analyzer từ chối
trace rỗng, batch thiếu, sai đường đi, tiếp tục sau consensus hoặc kết quả cuối
không khớp; không dùng cho trace self-verify hay trace bị cắt dở.

Kiểm offline:

```bash
.venv/bin/python -m pytest tests/test_self_consistency_diagnostics.py tests/test_cascade_router.py tests/test_cascade_telemetry.py
```
