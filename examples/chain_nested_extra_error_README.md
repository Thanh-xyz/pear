# AP463 — nested response errors (offline)

Regression cho các bước [Analyze → Solve → Verify → Tutor, week05:28–31](../docs/templates/weeks/week05.md#L28-L31).
Đây là regression offline với client giả lập, **chưa đánh giá chất lượng chain thật**;
không chứng nhận C3, rubric, nhãn routing hoặc model production.

Khi `extra` là `Mapping`, `extra.error` bằng `True`, chuỗi không rỗng
(kể cả whitespace), hoặc `Mapping` không rỗng tạo mã cố định `<step>_extra_error`.
Không sao chép nội dung marker, kể cả chuỗi giống identifier, vào error/exception.
Vắng marker, `None`, `False`, chuỗi rỗng và Mapping rỗng không phải lỗi nested.
Các kiểu khác không được suy diễn thành marker; `usage_missing` không phải lỗi.
Hợp đồng error ngoài cùng giữ nguyên và được ưu tiên.

Analyze lỗi chặn Solve; Solve lỗi chặn Verify; Verify lỗi chặn Tutor;
Tutor lỗi và C0/C1 lỗi không công bố `final_text`. Verify lỗi ở C3 vẫn dùng
thông báo từ chối an toàn hiện có; C2 giữ lời giải chẩn đoán theo hợp đồng cũ,
nhưng không công nhận verdict lỗi. Text trong trace không bị xoá.
Token/cost/latency quan sát được được giữ; `usage_missing` và
`prior_attempt_usage_unknown` tiếp tục lan truyền unknown theo hợp đồng hiện có.

```sh
.venv/bin/python -m pytest -q tests/test_chain_nested_extra_error.py tests/test_chain_response_error_boundary.py tests/test_chain_direct_response_contract.py tests/test_chain_usage_mapping_contract.py tests/test_chain_transport_exceptions.py
```
