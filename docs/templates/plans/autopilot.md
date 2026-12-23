# Autopilot: DeepSeek điều phối, worker `agy` làm liên tục

- **Trạng thái:** đã cài + test offline + smoke live 2 lượt (18/12/2026). **Chưa chạy queue thật.**
- **Quyết định của người dùng (18/12/2026):** task nhóm A **tự duyệt** (không duyệt queue; `start` trên run trống tự lập queue); 3 worker song song; chạy đến hết quota; worker **không** đọc
  toàn bộ templates; vòng lặp được chạy nhiều giờ (ngoại lệ có chủ đích cho quy tắc "không daemon").
  Codex hiện không dùng được → mọi worker đi qua Antigravity CLI (`agy`), vì OpenCode không login Google.
- **Code:** `src/autopilot.py` (logic thuần), `scripts/autopilot.py` (vòng lặp + CLI),
  `scripts/worker_run.py` (backend `agy`), `src/worker_brief.py` (brief gọn + JSON schema).
  Test: `tests/test_autopilot.py`.

## 1. Kiến trúc

```
Người dùng ↔ DeepSeek (hms-coordinator, OpenCode, miễn phí)
   │  khởi động / duyệt queue / duyệt nhóm B / đọc status / dừng
   ▼
scripts/autopilot.py  — vòng lặp Python, KHÔNG tốn token, chạy nền (setsid)
   ├─ Planner  : gemini-4-neon-high, chỉ đọc (--sandbox), structured output → queue
   ├─ Worker ×3: gemini-4-hydrogen-{low,medium,high,xhigh} | gemini-4-neon-medium (việc nặng)
   ├─ Cổng     : G1 hợp đồng JSON → G2 phạm vi ghi + lệnh kiểm allowlist + git diff --check
   ├─ Reviewer : gemini-4-neon-medium, chỉ đọc, đọc diff (chỉ task có sửa code)
   └─ Checkpoint: gọi DeepSeek (opencode run) mỗi 3 task → cập nhật templates + report
```

Agent giao tiếp **qua file**, không nhắn tự do ("tin nhắn để nhắc, file là hợp đồng"):

| File trong `data/processed/autopilot/<run>/` | Ai ghi | Nội dung |
|---|---|---|
| `queue.jsonl` | planner (qua autopilot) / `accept` | task: id, class, deps, role, model, access, write_scope, checks, acceptance, context_vi |
| `queue.proposed.jsonl` | `plan` | queue lần đầu chờ duyệt |
| `approvals.jsonl` | người dùng (`approve`) | duyệt/từ chối task nhóm B |
| `tasks/<id>/{brief.md,state.json,result.json,attempt*.jsonl}` | `worker_run.py` | vòng đời một worker |
| `snapshots/<id>.json`, `gates/<id>.json` | autopilot | bằng chứng cổng G2 |
| `inbox.jsonl` | autopilot | kết quả cuối mỗi task chờ DeepSeek đưa vào templates |
| `events.jsonl`, `autopilot.log`, `state.json` | autopilot | nhật ký quyết định, trạng thái |
| `STOP` | người dùng | dừng: ngừng giao mới, chờ worker đang chạy xong, checkpoint cuối |

## 2. Phân loại task

| Class | Nghĩa | Ví dụ |
|---|---|---|
| A | tự chạy | code/test offline, notebook, phân tích, docs ngoài `docs/templates/` |
| B | chờ `approve` | sửa file bị pin của job thu nhãn (đọc tự động từ `data/responses/*/plan.json`, hiện 44 file), lệnh kiểm ngoài allowlist, gọi API/live, đổi gold/split/threshold |
| C | không bao giờ tự chạy | test-once, commit/push/merge, xoá dữ liệu, đụng driver đang chạy |

Validator chặn: `write_scope` chứa file tracking (`docs/templates/**`, `AGENTS.md`, `.opencode/`…), `.env`,
`.git/`, đường dẫn tuyệt đối / `..`; role chỉ đọc có quyền ghi; vòng phụ thuộc; model ngoài danh sách.
Lệnh kiểm tự chạy chỉ gồm `pytest`, `py_compile`, `json.tool`, `jupyter nbconvert --execute`,
`git diff --check`, không có ký tự shell.

## 3. Vòng đời một task

`pending → running → (gate) → reviewing → done`; trượt cổng/review → trả lại **cùng conversation**
kèm phản hồi (`--conversation` + `--prompt-file`), tối đa 2 vòng → `blocked`.

- Worker tự báo BLOCKED → `blocked` (không ép).
- File ngoài phạm vi bị đổi trong lúc task chạy → `blocked` **ngay, không bảo worker hoàn tác**
  (thay đổi có thể là của người dùng). Task chạy song song và checkpoint DeepSeek được trừ ra.
- `PROVIDER_DOWN` (quota/lỗi provider) → `paused_quota`, giữ conversation, chạy tiếp khi quota về.
- Supervisor chết (`STALE`) → nối lại conversation, tối đa 4 lượt.

## 4. Quota và điểm dừng

- Đọc `agy usage` mỗi 5 phút (và ngay khi có lỗi quota). Gemini tuần ≤ `--floor-weekly` (mặc định 1%) →
  ngừng giao mới, chờ task đang chạy xong rồi dừng. 5 giờ ≤ `--floor-5h` (2%) → chờ đến giờ reset.
- Dừng khi: file `STOP`; hết `--max-hours` (mặc định 48); 4 task lỗi/BLOCKED liên tiếp; queue cạn và
  planner không ra task mới (tối đa 20 lượt nạp).
- Lỗi cạn quota trong lúc chạy không retry mù (phân loại `provider.quota`), lỗi tạm thời 429/5xx retry
  trong cùng conversation với backoff.

## 5. Tiết kiệm token

1. Vòng lặp, cổng G1/G2 và lệnh kiểm chạy bằng Python: 0 token.
2. Worker **không đọc templates** (~91k token/lượt). Planner trích `context_vi` (≤2.500 ký tự, có
   `path:dòng`) vào từng task; brief gọn chỉ yêu cầu đọc `AGENTS.md` + file của task.
3. Phần cố định của brief đứng trước để tăng cache (đo được 11,5k/16,7k token cache ở lượt đầu,
   23,8k cache ở lượt resume).
4. Model theo task: Hydrogen-medium mặc định, `-low` cho việc cơ học, Neon-medium chỉ cho việc nặng.
5. Review chỉ cho task đã qua G2 và có đổi file; reviewer đọc diff, không đọc cả repo.
6. DeepSeek chỉ được gọi ở checkpoint (mỗi 3 task), phiên mới, đầu vào là dòng inbox gọn.

## 6. Cách dùng (DeepSeek chạy các lệnh này theo yêu cầu người dùng)

```bash
R=data/processed/autopilot/$(TZ=Asia/Ho_Chi_Minh date +%Y%m%d-%H%M)
.venv/bin/python scripts/autopilot.py start   --run-dir $R        # MẶC ĐỊNH: tự plan + tự nhận nhóm A
# Tuỳ chọn, khi muốn xem queue trước:
.venv/bin/python scripts/autopilot.py plan    --run-dir $R        # Neon scout + queue đề xuất
.venv/bin/python scripts/autopilot.py accept  --run-dir $R
.venv/bin/python scripts/autopilot.py run     --run-dir $R --dry-run   # xem sẽ giao gì
.venv/bin/python scripts/autopilot.py start   --run-dir $R        # chạy nền
.venv/bin/python scripts/autopilot.py status  --run-dir $R --tasks
.venv/bin/python scripts/autopilot.py approve --run-dir $R AP007  # duyệt task nhóm B
touch $R/STOP                                                      # dừng êm
```

Khi autopilot đang chạy với checkpoint tự động, phiên DeepSeek tương tác **không ghi templates**
(tránh hai writer). Muốn DeepSeek tương tác tự xử lý inbox thì chạy với `--no-checkpoint`.

## 7. Đã kiểm / chưa kiểm

**Đã kiểm (18/12/2026):**
- Offline: `tests/test_autopilot.py` 33 test (validator, allowlist, lập lịch 3 slot, quota, cổng phạm vi,
  parse envelope `agy`, vòng phản hồi review, chặn khi sửa ngoài phạm vi, chờ duyệt nhóm B, pause/resume
  quota, file STOP) với worker giả.
- Live: `agy --mode accept-edits` ghi đúng 1 file, `git status` không đổi ngoài phạm vi; resume
  `--conversation` + prompt phản hồi nhớ ngữ cảnh lượt trước. Dry-run CLI đọc quota thật, 44 file pin,
  snapshot git thật.

**Chưa kiểm:**
- Planner Neon-high ra queue thật từ plan hiện tại (chất lượng task, kích thước `context_vi`).
- Checkpoint DeepSeek qua `opencode run` cập nhật templates đúng mẫu.
- Hành vi `agy` thật khi cạn quota (exit code/thông báo): đang phân loại bằng regex, có thể phải chỉnh.
- `--sandbox` có chặn ghi thật với reviewer/planner không (hiện dựa vào prompt + cổng G2 phát hiện).
- File bị gitignore (vd. `data/`) mà worker ghi sẽ không hiện trong G2 — giới hạn đã biết.
- Mức tốn quota thật cho mỗi task (lượt smoke ~17–20k token; task thật nhiều tool call hơn hẳn).
