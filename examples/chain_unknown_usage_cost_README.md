# AP393 — kế toán chain khi usage chưa đầy đủ (offline)

`src/chains/chain.py::_invoke_step` giữ `cost_usd=None` khi response có
`extra.usage_missing=True` hoặc `extra.prior_attempt_usage_unknown=True`.
Không dùng số đo chi phí của lần thành công để công bố tổng chi phí đầy đủ.

- `usage_missing`: cả ba token count và cost là `None`, kể cả payload ghi 0.
- `prior_attempt_usage_unknown`: chỉ cost là `None`; giữ token hiện tại hợp lệ.
- Hai cờ cùng bật: áp dụng quy tắc usage_missing. Latency hữu hạn vẫn giữ nguyên.
- Không cờ unknown: giữ chi phí đã đo, kể cả chi phí 0 hợp lệ; tổng đã biết
  vẫn cộng bình thường. Tổng có thành phần unknown tiếp tục là `None`.

## Kiểm offline

```bash
.venv/bin/python -m pytest tests/test_chain_unknown_usage_cost.py tests/test_chain_telemetry_contract.py tests/test_chains.py tests/test_proxy_router_accounting.py tests/test_chain_direct_response_contract.py
.venv/bin/python -m py_compile src/chains/chain.py
git diff --check
```

Fixture giả kiểm mapping/object, Analyze/Solve/Verify/Tutor, C0/C1, số 0 và
số đo dương, hai cờ riêng/cùng bật, cờ false, tổng ChainResult, ProxyPipeline
và SQLite. So với baseline không cờ, prompt, nội dung, verdict, tier, attempt,
số lời gọi và số vòng Verify không đổi. Test chặn network và default client.

## Phạm vi checklist và giới hạn

Đóng phần hợp đồng **kế toán offline** hỗ trợ tuần 5 dòng 44 (bảng
accuracy/cost/latency/số vòng Verify của C0/C1/C2/C2-mix) và tuần 6 dòng 22,
32 (pipeline/telemetry x_router). Không sửa tracking; coordinator cập nhật
phần bằng chứng offline sau review độc lập, **không tick benchmark thật**.
Không đo accuracy, latency hoặc pricing của model thật; giá/usage chưa xác
minh vẫn unknown/null, không phải miễn phí. Không gọi API, không đổi sinh,
retry, cache, định nghĩa nhãn hay ngưỡng; không sửa client bị pin.
