# Coordinator không biết khi nào worker xong — chẩn đoán và bản sửa (15/12/2026 18:47)

## Kết luận

Coordinator DeepSeek không có tín hiệu hoàn tất đáng tin: công cụ trạng thái cũ **không bao giờ** thấy worker
đang chạy, chỉ đọc 1 file output, và daemon retry chỉ đọc 3 file. Đã thay bằng supervisor ghi `state.json`
(tín hiệu duy nhất) và lệnh `worker_status.py --wait` chặn tới khi xong.

## Bằng chứng đã kiểm (thực chạy)

| Lỗi | Bằng chứng |
|---|---|
| `running_for()` dò `coord-tasks/<T>/` trong argv, nhưng đường dẫn chỉ nằm trong redirect `> run.json` của shell | `ps` lúc 18:45: 3 process `opencode run --session ses_d86b2… --continue …` sống (PID 85093/85103/85117) — argv không có `coord-tasks`; `worker_status.py` cũ báo T31–T33 `NO RESULT` |
| Status chỉ đọc `run.json` | T31 có 22 file `run*.json`, T33 có 29 |
| `worker_retry.sh` `have_verdict` chỉ đọc `run.json/run2/run3` | mã nguồn dòng ~20–30; worker xong ở `run≥4` sẽ bị nhắc lại vô hạn |
| Restart không truyền `--agent/--model` | biến `MODEL` khai nhưng không dùng; `default_agent = hms-coordinator` trong `.opencode/opencode.json` (chưa kiểm agent thực tế của lượt nối) |
| Retry cố định 120 s, không dừng khi provider sập dài | `worker-retry.log`: 29 vòng liên tiếp 11:52Z→11:46Z, mọi `runN.json` ~4,3 KB = 11 sự kiện `retry` 503 + 1 `error` |

## Bản sửa

- `scripts/worker_run.py` (mới): `launch` khởi động supervisor `setsid`; supervisor chạy `opencode run` với
  `--agent/--model` tường minh, lượt sau dùng `--session <id>`; phân loại mỗi lượt từ event stream (verdict trong
  `text` part / `error` / `step_finish reason=stop`); retry 429/5xx/`provider.*` với backoff 60→900 s, tối đa 12 lượt
  hoặc 3 giờ; ghi `state.json` atomic + heartbeat 15 s; kết thúc ghi `result.json` (DONE) và `.done`.
- `scripts/worker_status.py` (viết lại): đọc `state.json`, kiểm PID supervisor + heartbeat → `STALE`;
  task cũ đọc **mọi** `run*.json` (`RUNNING?` nếu file mới ghi < 120 s); `--wait --timeout` exit 0/1/3.
- Cập nhật quy trình: `AGENTS.md`, `.opencode/agents/hms-coordinator.md` (bước 3 trước đây vẫn bảo dùng subagent),
  `docs/templates/plans/hms-worker-flow.md`. `worker_retry.sh` ngừng dùng (không sửa vì daemon đang chạy file đó).

## Kiểm chứng

Giả lập `OPENCODE_BIN` (lượt 1 trả `error` 503, lượt 2 có `--session` trả khối JSON verdict):
`launch` → `--wait` exit 0 sau ~32 s; `state.json` = DONE, attempt 2, session giữ nguyên, `result.json` đúng.
Chạy `worker_status.py` trên dữ liệu thật: T26/T28 `DONE BLOCKED`, T31–T33 `RUNNING?`.

## Giới hạn / chưa kiểm

- Chưa chạy supervisor với Codex thật (provider đang 503 liên tục từ ~17:46).
- `opencode run` mặc định nối vào *background service*; nếu service restart, lượt đang chạy có thể chết — supervisor
  sẽ coi là lỗi và retry trong cùng session, nhưng chưa đo. Có thể thêm `--standalone` nếu cần cô lập.
- Chưa có test pytest cho `worker_run.py`; mới kiểm bằng giả lập thủ công.

## Bước tiếp

1. Để `worker_retry.sh` tự dừng (MAX_ROUNDS=30) hoặc kill PID 63610.
2. Khi Codex hết 503: relaunch T31–T33 bằng `worker_run.py launch --session <id>` (session id trong log trên).
