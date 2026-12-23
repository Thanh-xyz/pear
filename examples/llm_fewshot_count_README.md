# AP201 — ablation số lượng few-shot, chỉ offline

Harness dùng `LLMRouter` và `build_difficulty_prompt` hiện có; không sửa router,
threshold (0.5), định nghĩa tầng hay prompt chung. Khác AP188 (đổi thứ tự) và
AP192 (đổi định dạng), ở đây chỉ đổi prefix ví dụ: **0/2/4/6** trong cùng thứ tự
đã khóa. Sáu ví dụ synthetic train gồm 2 dễ, 2 vừa, 2 khó; ba câu synthetic eval
giữ nguyên nội dung và thứ tự ở cả bốn cấu hình. Không đọc dataset thật.

`SCHEDULE` khóa JSON theo count/ID trước chạy, không phụ thuộc kết quả để chọn
cấu hình. Fake client ghi prompt đầy đủ, hash, kích thước UTF-8 và response;
kiểm prompt chính xác trước khi trả JSON. Manifest ghi ID, split, nguồn, hash
record/nội dung, hash bộ fixture/lịch trả lời và danh sách ID từng cấu hình.
Kiểm disjoint ID/nội dung train–eval, không chọn ví dụ từ eval.

```sh
.venv/bin/python examples/llm_fewshot_count_offline.py --output data/processed/autopilot/20261222-sol2/artifacts/AP201/result.json
.venv/bin/python -m pytest tests/test_llm_fewshot_count_offline.py
```

Một lần chạy = 4 × 3 = **12 fake requests**, đúng một lần/câu/cấu hình.
`observations` là bảng JSON gồm difficulty, tier, parse_error, error, cost,
latency và kích thước prompt; `observation_table(result)` trả pandas DataFrame.
`summaries` dùng telemetry thật của router, không gọi lại để tổng hợp.
Không đánh đồng parse failure với model sai hay nhãn routing 3.

Latency trong response là **synthetic**, không phải wall-clock hoặc latency model:
hai ID có `(count + 1)/1000` giây, ID green thiếu latency giữ `null`.
Cost và tokens đều chưa đo, giữ `null`, không ghi giá bằng 0. Kích thước prompt
đếm thật ký tự/byte, không suy token hay giá từ đó. Không có live API/cost test.

Đây **không phải đo chất lượng, overhead live hay giá thực**, không có gold,
accuracy hoặc cấu hình thắng để dùng thật. Bằng chứng chỉ đóng phần offline
kiểm prompt của week04:31; **chưa đóng đánh giá val/overhead week04:34**.
Test chặn socket/default client, kiểm prompt thật, ngân sách request, manifest,
tái lập, không sửa fixture, null telemetry và JSON round-trip.
