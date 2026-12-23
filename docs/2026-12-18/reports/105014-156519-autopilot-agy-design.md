# Autopilot: DeepSeek điều phối, 3 worker `agy` chạy liên tục

- **Run ID:** `105014-156519-autopilot-agy-design`
- **Ngày (VN):** 2026-12-18
- **Trạng thái:** **DONE (cài đặt + kiểm offline + smoke live 2 lượt).** **Chưa chạy queue thật.**
- **Liên kết:** [Plan autopilot](../../templates/plans/autopilot.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md)
- **Artifact smoke:** `data/processed/autopilot/smoke-20261218/` (`brief.md`, `feedback.md`, `hello.txt`, `tasks/S1/{state.json,result.json,attempt01.jsonl}`)

## 1. Yêu cầu và quyết định của người dùng

DeepSeek điều phối, giao việc cho worker Google liên tục theo plan có sẵn; scout và lập plan bằng model mạnh
trước khi chia việc; phải qua kiểm duyệt; tối ưu token. Codex không dùng được, nên worker chỉ có `agy`.
Người dùng chốt: **3 worker song song, chạy đến hết quota, worker không đọc toàn bộ templates, vòng lặp nhiều
giờ, việc nặng dùng `gemini-4-neon-medium`**. Claude trong gói Google bị loại vì quota quá ít.

## 2. Tìm hiểu "chief"

- `agy agents` trống; không có agent tên "chief". `agy models` có `gemini-pro-orchestrator(-neon)`.
- Công cụ tên Chief (ccwukong/Chief) hỗ trợ OpenCode + agy nhưng **chỉ chạy macOS**; Agent Command Center
  (vai "Chief", cầu MCP `delegate_to_agent`/`send_report`) hướng Windows, không hỗ trợ OpenCode; "Chief of Staff"
  là tên mô hình (coordinator sống lâu kiểm, phiên ngắn làm; "file là hợp đồng"). → Tự làm trong repo.
- Forum Google (người trả lời có vẻ là phía Google, trang không ghi rõ): Orchestrator mode của agy dùng Neon làm
  planner, executor chỉ Hydrogen/Claude Sonnet; subagent kiểm bị hạ xuống Hydrogen. Gọi `agy` bản gốc headless
  là được phép nếu không trích token OAuth; không dùng làm proxy model thô; các phiên dùng chung quota.

## 3. Việc đã làm (file)

| File | Thay đổi |
|---|---|
| `scripts/worker_run.py` | Backend `agy` (mặc định): `agy -p --output-format json --json-schema`, `--conversation` resume, `--prompt-file` phản hồi, `--access read→--sandbox / write→--mode accept-edits`, phân loại lỗi `provider.quota` (dừng) vs tạm thời (retry), `AGY_CLI_DISABLE_AUTO_UPDATE=true`, số attempt không bị ghi đè khi relaunch |
| `scripts/worker_status.py` | Sửa lỗi có sẵn: `KeyError 'verdict_obj'` khi gọi ngay sau `launch` (chưa có `state.json`) → trạng thái `STARTING` |
| `src/worker_brief.py` | `compact=True` (không đọc templates), `result_json_schema()` cho `--json-schema` |
| `src/autopilot.py` | Queue/Task, validator (scope cấm, file pin → B, allowlist lệnh kiểm, vòng phụ thuộc), lập lịch 3 slot không chồng scope, quota `agy usage`, snapshot git + cổng phạm vi, brief worker/review/planner/checkpoint |
| `scripts/autopilot.py` | Vòng lặp + CLI `plan/accept/run/start/status/approve`, review độc lập, phản hồi tối đa 2 vòng, pause/resume quota, checkpoint DeepSeek, dừng bằng `STOP` |
| `tests/test_autopilot.py` | 33 test offline (worker giả) |
| `AGENTS.md`, `docs/AGENT_TEAM.md`, `.opencode/agents/hms-coordinator.md` | Kênh `agy` hiện hành, ngoại lệ đọc templates, ngoại lệ chạy nền nhiều giờ, cách DeepSeek dùng autopilot |
| `docs/templates/plans/autopilot.md`, `plans/README.md` | Thiết kế + chỉ mục |

## 4. Kiểm chứng đã chạy

| Kiểm | Kết quả |
|---|---|
| `.venv/bin/python -m pytest -q tests/test_autopilot.py tests/test_worker_brief.py tests/test_worker_orchestrator.py` | **74 passed** |
| Live S1: `worker_run.py launch --backend agy --model gemini-4-hydrogen-low` ghi 1 file nháp | DONE/PASS, exit 0, file đúng nội dung, `git status` không đổi; token in 16.697 / out 940 / cache 11.530 |
| Live S1 resume: `--session <conversation> --prompt-file feedback.md` | DONE/PASS, cùng conversation, nhớ dòng lượt trước, thêm đúng dòng 2; token in 19.275 / out 1.574 / cache 23.803 |
| `autopilot.py run --dry-run` (queue mẫu 4 task, xoá sau khi kiểm) | quota thật đọc được (Gemini tuần 37%, 5h 60%); giao AP001+AP002; AP003 (`src/llm_client.py`, file pin) chờ duyệt; AP004 chờ phụ thuộc; 44 file pin; snapshot git 61 file |

## 4b. Chạy thử planner (11:00)

**Planner chạy thật (11:00):** `autopilot.py plan` (Neon-high, chỉ đọc) 3 phút, 8 task đề xuất, 0 bị validator loại (6 class A, 2 class B đúng vì chạm file pin H5/T26); token in 67k/out 33k/cache 299k; quota 5 giờ 60→56%, tuần giữ 37%. Hai lỗi test planner nêu có thật; lỗi `test_documentation_layout` là do dashboard chưa link report mới → đã sửa, bỏ AP005. Queue chờ duyệt: `data/processed/autopilot/20261218-1100/queue.proposed.jsonl` (7 task).

## 5. Giới hạn / chưa kiểm

- Chưa chạy planner Neon-high trên plan thật; chất lượng queue, `context_vi` chưa biết.
- Chưa chạy checkpoint DeepSeek thật (`opencode run --agent hms-coordinator`).
- Phân loại lỗi cạn quota của `agy` dựa trên regex; chưa thấy thông báo thật.
- `--sandbox` chưa được chứng minh chặn ghi; reviewer/planner chỉ đọc dựa vào prompt + cổng G2.
- File gitignored (vd. `data/`) worker ghi không hiện trong cổng G2.
- Chi phí quota mỗi task thật chưa đo (smoke ~17–20k token/lượt; task thật nhiều tool call hơn).

## 6. Bước tiếp

1. `autopilot.py plan` trên plan hiện tại → người dùng duyệt queue → `accept`.
2. Chạy thử có giới hạn (vd. `--max-hours 2`) để đo quota/task và kiểm checkpoint, rồi `start` chạy đến hết quota.

## 7. Git

Chỉ thay đổi local, không stage/commit/push.
