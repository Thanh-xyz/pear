# AP286 — giao diện pandas cho AP201 (offline)

Mở `notebooks/llm_fewshot_count_offline.ipynb`, Run All từ kernel sạch.
Notebook import `run_experiment` và `observation_table` từ harness AP201;
không viết lại prompt, audit, quy tắc router hoặc threshold. Một lần Run All
gọi harness đúng một lần: **12 fake requests = 4 count × 3 eval IDs**.
Lịch trả JSON khóa trước; không chạy lại để chọn cấu hình tốt nhất.

## Bằng chứng và thao tác

- Bảng observation đối chiếu payload; manifest gồm train prefix 0/2/4/6,
  eval IDs bất biến, nguồn/split và hash record/question/fixture/schedule.
- Chọn `selected_count`, `selected_id`, rồi chỉ chạy cell filter để xem
  observation, hash/kích thước prompt và response ledger đã lưu trong RAM.
  `filter_cached` trả deep-copy, không gọi router. Mẫu mặc định `not_reviewed`.
- Sáu panel tách difficulty, tier, parse failure, prompt bytes, latency simulated
  và missing telemetry. Mẫu số 3 requests/count; mean latency chỉ gồm 2 known/3.
  Cost và tokens unknown 3/3, giữ None/null; không suy token/giá từ prompt bytes.
- Payload SHA-256 nhận diện toàn bộ lần chạy deterministic, không cần seed ngẫu nhiên.
  Fixture có 6 train và 3 eval synthetic, không đọc dataset thật.

## Ánh xạ checklist (không tick nghiệm thu live)

- **week04:31**: JSON difficulty, sáu few-shot train và các prefix được truy nguyên
  qua manifest/prompt ledger; bảng và panel phân biệt difficulty với tier và parse error.
  Chỉ hoàn thiện giao diện minh họa offline; chưa đánh giá val thật hay tối ưu số ví dụ.
- **week04:34**: prompt bytes đo trực tiếp, telemetry của chính router từ harness;
  latency chỉ simulated seconds (panel đổi sang ms), 1/3 missing mỗi count;
  cost/token unknown. Chưa đo overhead live/wall-clock hoặc giá thực.

```sh
.venv/bin/python -m pytest tests/test_llm_fewshot_count_notebook.py tests/test_llm_fewshot_count_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/llm_fewshot_count_offline.ipynb --inplace
git diff --check
```

Test xóa output rồi thực thi kernel mới, chặn socket/DNS và default model client,
spy đúng một lần gọi harness trong notebook, đối chiếu bảng/ledger/hash, mọi tổ hợp
lọc count/ID (kể cả rỗng), deep-copy, missing values, dữ liệu biểu đồ và PNG.
Report/hash/ảnh kiểm nằm trong
`data/processed/autopilot/20261222-sol2/artifacts/AP286/`.
