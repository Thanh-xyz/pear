# AP288 — giao diện pandas cho đối chứng AP203

Mở [notebook](../notebooks/verify_oracle_control_offline.ipynb), chọn kernel của
`.venv`, Restart & Run All. Chạy từ repo root hoặc `notebooks/` đều được.
Notebook gọi `examples.verify_oracle_control_offline.run_example()` **một lần**;
lọc/biểu đồ chỉ dùng payload cached, không chạy thêm chain hoặc inference.
Không sửa harness, chain, prompt, verdict, threshold hay gold production.

## Đọc kết quả

- Seed 203, fixture/scoring SHA-256 canonical được kiểm và hiển thị. 7 ID ×
  C2/C3 × observed/oracle = **28 runs, 14 cặp**. Hai nhánh cùng tape Solve;
  feedback giữ nguyên và không điều khiển tape. Attempt Solve chung có ledger
  giống nhau. Đây là stop/retry control, **không** là AP282 feedback control hay
  AP283 retry-budget sweep.
- `rows`, `pairs`, `runs` lấy nguyên payload của
  [harness AP203](verify_oracle_control_offline.py). Correctness dựa scoring
  độc lập khóa trước execution; oracle không làm gold cho observed.
- `summary` tách đúng/đã chấm/N=7 cho Solve cuối và Solve được chấp nhận;
  null không là sai, delivered không là đánh giá chất lượng sư phạm Tutor.
  Findings false accept/reject đếm theo **attempt**, không theo runs.
- Hình delta là **observed − oracle**, n=14 cặp, với calls, retries,
  synthetic USD và synthetic latency seconds. `delta_cost_usd` thực luôn
  null/unknown; không fill 0. $0.001/call và 0.25 s/call là giả định fixture,
  không là billing hoặc latency đo trên model thật.
- Sửa `selected_id`, `selected_config`, `selected_arm`, rồi chạy riêng cell
  cuối. `None` chọn tất cả; selector lạ trả bảng rỗng giữ schema.
  `filter_cached(table, ...)` trả bản sao kể cả nested JSON/events, không sửa
  fixture/cache. Toàn bộ trace không bị dump mặc định; chỉ 10 calls của cặp
  `false_reject_harm/C3` và 3 Verify events được chọn. Mẫu là `not_reviewed`.
- Trace có actual next action (retry/next/Tutor/terminal), attempt, parsed
  verdict, transport error, prompt/response, shared Solve ledger parity.
  Action chỉ được đọc từ adjacency thực tế, không viết lại policy.
  `unknown` khác lỗi availability `verify_error`; thiếu Solve không suy sai.

## Kiểm offline

```bash
.venv/bin/python -m pytest tests/test_verify_oracle_control_notebook.py tests/test_verify_oracle_control_offline.py
.venv/bin/jupyter nbconvert --to notebook --execute notebooks/verify_oracle_control_offline.ipynb --inplace
git diff --check
```

Test chạy mọi code cell từ kernel sạch có chặn socket/DNS/default client,
spy đúng một lần gọi harness, so payload rows/pairs/runs và events với AP203,
kiểm parity dữ liệu biểu đồ, mẫu số accuracy, filter kể cả rỗng và nested
nonmutation. Chạy thêm từ cwd `notebooks/` để kiểm đường dẫn.

## Ánh xạ phạm vi và giới hạn

- **week05:30**: minh họa Verify và quay lại Solve qua actual retry trace.
- **week05:38**: truy false accept/false reject theo ID/config/attempt, Tutor
  sau Verify hợp lệ vẫn có thể giao lời giải sai trong fixture.
- **week05:44**: summary accuracy kèm coverage/mẫu số, calls, retry, Verify
  rounds, synthetic cost/latency; chi phí thực unknown.

Chỉ bằng chứng cơ chế synthetic, **không là kết quả chính thức** hoặc suy luận
nhân quả trên model thật. Chưa chạy **20 câu khó thật**, chưa đánh giá Tutor
thật, chưa chọn chain chính; các mốc tuần không được đánh dấu hoàn tất từ UI.
Xem [thiết kế AP203](verify_oracle_control_README.md) cho định nghĩa gốc.
