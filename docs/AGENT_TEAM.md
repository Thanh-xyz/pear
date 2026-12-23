# Bộ agent chuyên biệt của project

**Thiết kế:** một coordinator (agent chính của phiên) và tám subagent. Cấu hình ở `.codex/config.toml`, từng vai trò ở `.codex/agents/<name>.toml`. Model, effort, provider và quyền kế thừa parent; không có key trong cấu hình team.

## Vai trò và ownership

Phạm vi dưới đây chỉ là phần có thể giao; task cụ thể phải cấp đúng file cho writer. Reviewer chỉ đọc theo instructions, không phải sandbox riêng.

| Vai trò | Chuyên môn | File có thể được giao ghi | Không được tự làm |
|---|---|---|---|
| Coordinator — agent chính | Chia việc, ownership, tích hợp, nghiệm thu | `.codex/**`, AGENTS/WORKFLOW, config chung, index/progress, kết luận cuối | Không bỏ qua bằng chứng/review hoặc tự push/merge |
| `source_curator` | HF/schema/revision/license, snapshot/manifest | `scripts/fetch_data.py`, `src/data_sources.py`, test tương ứng, snapshot riêng | Không sửa gold, split hoặc `build_dataset.py` |
| `data_engineer` | Pandas/schema/correction/dedup/grouped split | `src/data_quality.py`, `scripts/build_dataset.py`, `scripts/audit_dataset.py`, test được giao | Không tự chọn gold unresolved hoặc sửa notebook/source adapter |
| `math_reviewer` | Kiểm toán học độc lập theo ID/hash | Không ghi; trả đề xuất cho parent | Không sửa dataset/correction hoặc coi review của trợ lý là human review |
| `notebook_analyst` | Bảng, biểu đồ, filter và Run All | Notebook và artifact riêng theo run-id | Không viết lại audit logic, đổi threshold/gold hoặc ghi dataset |
| `model_engineer` | Client/API/prompt/retry/usage/cost | Module client/prompt/runner và test được giao | Không đọc key trực tiếp, gọi live/batch ngoài hợp đồng hoặc đổi nhãn routing |
| `qa_reviewer` | Correctness/regression/leakage/race/test gaps | Không ghi; chỉ chạy check được giao với artifact riêng | Không sửa phần đang review rồi tự nghiệm thu |
| `research_reader` | Paper/API docs/dataset card từ nguồn sơ cấp | Chỉ file notes được giao, nếu có | Không bịa metric/license hoặc đổi code/config |
| `report_writer` | Tổng hợp report từ artifact/bằng chứng | Một file report được cấp theo run-id | Không tự chạy lại pipeline, sửa lịch sử/index/progress hoặc tự ghi PASS |

Bảng trên mô tả phạm vi ownership có thể giao; việc có file hoặc role config không tự chứng minh tính năng/đầu ra đạt nghiệm thu.

## Điều phối và chạy nền

- Tối đa **3 subagent đang mở ngoài coordinator**. Không bật tất cả vai trò cho mọi việc; xếp hàng nếu hết slot.
- Chỉ giao song song các phần độc lập. Một file chỉ có một writer; không dùng ownership như thể đó là khóa filesystem cứng.
- Subagent không tự spawn tiếp. `max_depth=1` bổ sung giới hạn cho backend V1; backend V2 có thể không dùng tham số này, nên coordinator/instructions vẫn phải giữ cây một cấp.
- Luồng chính: coordinator → specialist → kết quả → reviewer độc lập → coordinator tích hợp/report. Không giao writer và reviewer cùng nghiệm thu một thay đổi.
- Parent tiếp tục việc độc lập trong khi child chạy. Thu kết quả theo task_id, kiểm bằng chứng, xử lý xung đột và đóng/giải phóng thread sau khi xong.
- Trạng thái job: `queued → running → completed | blocked | failed | cancelled`. Completed chỉ có nghĩa nhiệm vụ được giao đã xong; mức PASS/WARN/BLOCKED của kết quả được ghi riêng.
- Job hữu hạn trong runtime Codex, không phải dịch vụ cron/daemon 24/7. Ngoại lệ duy nhất (người dùng quyết định 18/12/2026): `scripts/autopilot.py` được chạy nền nhiều giờ đến khi hết quota/queue/`STOP`; không cài cron/scheduler. Xem [plans/autopilot.md](templates/plans/autopilot.md).

## Hợp đồng giao việc và bàn giao

Dùng [mẫu task](templates/forms/agent-task.md) và [mẫu result](templates/forms/agent-result.md). Mỗi task có mục tiêu, input/hash, danh sách file được đọc/ghi, phần cấm, đầu ra, kiểm tra cần chạy, giới hạn/dừng và reviewer.

Root giữ cấu hình chung, docs/templates/{README,progress,next-steps}.md, checklist tuần và chỉ mục report theo ngày. `report_writer` chỉ tạo bản report riêng; root kiểm và cập nhật điều hướng/tracking. Thư mục ngày không có plan/progress/notes chung. File ngoài ownership đã thay đổi thì dừng ghi, đọc lại và báo conflict, không tự ghi đè.

Không đọc/in `.env`, `.secrets`, auth nội bộ Codex, header hoặc dump env. Reviewer có thể được yêu cầu read-only nhưng vẫn kế thừa quyền host; instructions không tạo deny-read cứng. Không đổi sandbox/approval trong file custom agent vì không thay được quyền parent theo cơ chế hiện tại.

Live API model của project chỉ được làm khi task giao rõ provider/endpoint/model, phạm vi dữ liệu, lượt/token/chi phí. Không lẫn catalog với inference hay benchmark; không lẫn unknown với miễn phí. Các lời gọi model của runtime Codex phục vụ subagent nằm trong phiên điều phối đã được người dùng yêu cầu.

## Điều phối bằng OpenCode với DeepSeek HMS

Khi phiên mở trong OpenCode tại repo, luồng hiện hành là `.opencode/` (chi tiết ở
[plans/hms-worker-flow.md](templates/plans/hms-worker-flow.md)):

| Thành phần | File | Model |
|---|---|---|
| Coordinator mặc định | `.opencode/agents/hms-coordinator.md` | `hms/deepseek-v4.1-flash-free` (miễn phí, 100M token) |
| 8 worker cùng tên role dưới đây | `.opencode/agents/<role>.md` | `codex/gpt-6.3-astra#medium` (`qa_reviewer` dùng `#high`) |
| Hợp đồng báo cáo | `.opencode/worker-contract.md` | — |
| Brief + kiểm kết quả | `src/worker_brief.py`, `scripts/worker_brief.py` | — |

Vai trò, ownership và quy tắc ghi vẫn theo bảng phía trên; `.codex/agents/<role>.toml` là nguồn chuyên môn gốc
mà mỗi subagent `.opencode` buộc phải đọc. Coordinator chỉ nhận JSON gọn; nội dung dài nằm trong artifact của
worker. `scripts/run_worker.py` (backend `codex exec`) vẫn giữ cho tương thích nhưng không phải đường chính.

## Kích hoạt và kiểm tra

1. Chạy `python -m scripts.check_agents` để kiểm cấu trúc/team policy, không inference hay đọc key.
2. Mở phiên Codex mới tại project để nạp config/role mới. Trong CLI dùng `/subagents` để xem các thread đang chạy.
3. Project-local config cần được Codex đánh dấu trusted. Nếu host đang bỏ qua config vì trust, không tự sửa global trust hoặc dùng cờ bỏ sandbox. Nêu rõ trạng thái và cách chọn Trust thư mục này trong client.
4. Chỉ delegate khi người dùng yêu cầu hoặc plan/instructions áp dụng yêu cầu. Nếu runtime phiên hiện tại chưa nạp custom role, coordinator có thể đọc file role được giao và chuyển nguyên instructions + hợp đồng vào built-in worker/explorer phù hợp; phải báo rõ đây là explicit-instruction delegation, không giả vờ native custom role đã được nạp.
5. Không đặt provider, token, model mới hoặc quyền rộng hơn trong `.codex/`. Để kế thừa model/provider đang dùng của parent, tránh chọn model không có trong key hiện tại.

Ví dụ giao việc:

```text
Đọc AGENTS và kế hoạch gần nhất. Dùng source_curator đặc tả manifest bốn nguồn,
math_reviewer review các ID nghi lỗi theo snapshot đã ghi, qa_reviewer rà contract
correction/grouped split. Chỉ đọc/đặc tả, không tải dữ liệu hay gọi API model.
Tối đa 3 subagent; coordinator tiếp tục chuẩn bị contract, chờ kết quả và tổng hợp report.
```

## Tham chiếu đã kiểm

- Codex subagents/custom agents: `https://learn.chatgpt.com/docs/agent-configuration/subagents`.
- Config schema nguồn OpenAI: `https://github.com/openai/codex/blob/main/codex-rs/core/config.schema.json`.

Kiểm runtime phải nêu phiên bản CLI, project config có được nạp hay đang bị bỏ qua do trust, role đã đăng ký hay mới có file, và agent đã chạy thật hay chỉ kiểm TOML.

## Trạng thái kiểm ngày 29/11/2026

- `codex-cli 0.171.0`: startup config mặc định thành công. App-server `config/read` (không tạo turn inference) thấy project layer không bị tắt, đủ 8 registration, concurrency 3 và depth 1.
- Runtime phiên tiếp nối đã cung cấp đủ 8 custom role; đã spawn native `qa_reviewer` để review validator/config và thu kết quả. Chưa chạy công việc chuyên môn thật của cả tám vai trò; kiểm này không chứng nhận chất lượng dataset/model.
- `--strict-config` báo `configLoad` ở file ngoài project. Phiên này giữ nguyên global config/trust; kết quả startup mặc định và `config/read` ở trên được ghi riêng.
- `scripts.check_agents` chỉ kiểm tĩnh cấu trúc/policy team: không gọi app-server/model, không đọc key. Validator từ chối registration trỏ sai tên role, kiểu depth không phải integer, path lỗi và config symlink; output che credential-like literal khớp mẫu nhận diện. Đây không phải bộ quét mọi dạng secret.

## Bắt buộc cập nhật templates sau mỗi kết quả

- Tất cả8 role phải đọc docs/templates/README.md, docs/templates/progress.md, docs/templates/next-steps.md và tuần được giao trước khi thực hiện; trạng thái trong templates là nguồn hiện hành, history/report là bằng chứng theo thời điểm.
- Mỗi kết quả, kể cả partial/fail/blocked, trả templates_delta ngay: task_id, tuần, trạng thái cũ/mới, đạt/chưa đạt, số liệu/phạm vi, artifact/ID/hash và checkbox đề nghị đổi. Không chờ toàn bộ nhiệm vụ xong mới báo một lần.
- Coordinator kiểm bằng chứng rồi cập nhật templates ngay khi nhận kết quả, không chờ cuối phiên/tuần. File tracking chung chỉ một writer là coordinator, trừ khi giao ownership rõ và tuần tự; reviewer giữ read-only.
- Kết quả tạo report nằm trong docs/YYYY-MM-DD/reports theo src.reporting.new_report_run; notes dùng chung ở docs/templates/notes. Report không thay bảng nhiệm vụ/tiến độ chung.
- Parent chưa cập nhật tracking và link report/artifact thì chưa đóng bàn giao. instructions mới cần được client nạp ở phiên sau; kiểm TOML/tĩnh không phải chứng nhận runtime đã reload hoặc các role đã chạy.
