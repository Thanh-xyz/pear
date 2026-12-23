# AP212 — đối chứng drift tại ranh giới Tutor

Chạy từ thư mục gốc, không API hoặc credential:

```bash
.venv/bin/python -m examples.tutor_rewrite_drift_offline
.venv/bin/python -m pytest tests/test_tutor_rewrite_drift_offline.py -q
```

Harness gọi `run_chain` thật với client giả, C3 và C3-mix, không retry:
Analyze → Solve → Verify → Tutor. Ba fixture (Solve đúng, telemetry thiếu,
Solve sai nhưng Verify vẫn đạt) × hai cấu hình × bốn nhánh = 24 execution.
Các nhánh giữ đáp án, đổi thành sai, trả rỗng và hint không tiết lộ đáp án.
Trong mỗi nhóm, câu hỏi, response, prompt, tier và trace trước Tutor giống nhau;
ba nhánh full còn giữ nguyên cả prompt Tutor. Nhánh hint chỉ đổi mode tại Tutor.

Oracle `4` khóa trong fixture trước chạy, không lấy verdict Verify làm gold.
Exact-match chỉ nhận hai câu trả lời synthetic đã liệt kê; **không phải bộ chấm
toán, chấm lập luận hay rubric tự động**. Hint không có đáp án cuối giữ correctness
`null`, không phải sai; response rỗng là `tutor_invalid_text`, correctness `null`.
Verify đạt mô tả Solve được self-check, không chứng nhận final Tutor chính xác.
Fixture false-positive còn chứng minh Verify không quyết định gold của Solve.

`results_table(payload)` là bảng pandas object giữ None; `runs` lưu trace,
prompt ledger và accounting riêng pre-Tutor/Tutor/total cho mọi metric. Một Tutor
thêm đúng một call, kể cả lỗi; cost/usage thiếu ở bất kỳ stage nào giữ null.
Các con số có sẵn là telemetry giả, không phải billing thực. JSON dùng
`allow_nan=False`, round-trip kiểm đầy đủ; SHA-256 fixture và upstream được ghi.
Fixture được deepcopy và kiểm không mutate; default client và socket connect bị chặn.

Chỉ đóng tiểu tiêu chí đối chứng offline rủi ro viết lại của week05:31/:50.
Không thay chấm Tutor thật, rubric đúng toán, đánh giá 20 câu, đối chiếu judge hay
kiểm thiên lệch week05:51; không đổi chain, prompt, evaluator, routing hoặc dữ liệu thật.
