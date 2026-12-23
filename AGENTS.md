# Quy ước bắt buộc cho các phiên làm việc

## Bắt đầu phiên

1. Đọc `docs/WORKFLOW.md` và `docs/README.md`.
2. Đọc `docs/templates/README.md`, `docs/templates/progress.md`, `docs/templates/next-steps.md`, checklist trong `docs/templates/weeks/` liên quan và report bàn giao cuối cùng. Templates là trạng thái hiện hành dùng chung, không tìm tiến độ trong thư mục ngày.
3. Kiểm `git status --short --branch`; bảo toàn thay đổi có sẵn, không tự reset/revert/clean.
4. Nêu mục tiêu/phạm vi; tiếp tục đúng ưu tiên từ plan, không lặp lại việc đã hoàn tất.

> **Ngân sách đọc (bắt buộc, cho mọi agent kể cả coordinator).** Các file ở mục 1–2 rất lớn
> (`templates/README.md` ~53 KB, `progress.md` ~63 KB, `next-steps.md` ~59 KB, `weeks/weekNN.md` ~73 KB).
> Đọc trọn cả bộ tốn ~91.000 token **mỗi lượt**, và với provider không có cache thì chi phí nhân lên theo số bước.
> Vì vậy:
> - Đọc **≤40 dòng đầu** của `progress.md` và `next-steps.md` — phần đầu là trạng thái hiện hành.
> - Chỉ mở đúng mục/tuần liên quan khi task cần; không đọc cả file theo thói quen.
> - Trước khi dò tìm gì, dùng `rg -n` / `wc -l` để định vị; không `cat`/`sed` toàn file.
> - Ngân sách cứng cho một câu hỏi: **≤6 tool call**. Chạm mốc thì trả lời bằng dữ liệu đã có và nêu phần chưa kiểm.
> - Không nhồi lại nội dung đã đọc vào câu trả lời; trích ngắn kèm đường dẫn.


## Tổ chức và báo cáo

- Kế hoạch, tiến độ, nhiệm vụ, checklist tuần và notes chung đặt cố định trong `docs/templates/`: `README.md`, `progress.md`, `next-steps.md`, `project.md`, `weeks/`, `notes/`.
- Ngoài cùng chỉ giữ bốn file dùng chung trên; plan chi tiết vào `plans/`, mẫu soạn thảo vào `forms/`, checklist chuyên môn vào `checklists/`, snapshot cũ vào `history/`.
- `docs/YYYY-MM-DD/` theo ngày Việt Nam (`Asia/Ho_Chi_Minh`) chỉ có `reports/` và README liệt kê báo cáo các đợt đã thực hiện. Không tạo plan/progress/notes hoặc backlog theo ngày.
- Dùng mẫu ở `docs/templates/`. Report tự động dùng `src.reporting.new_report_run`, có giờ trong tên và không ghi đè lần trước.
- **Mỗi khi có kết quả mới phải cập nhật templates ngay**, kể cả kết quả một phần, FAIL, BLOCKED hoặc kết quả subagent; không đợi cuối phiên/cuối tuần. Coordinator cập nhật `docs/templates/progress.md`, `docs/templates/next-steps.md`, checklist tuần liên quan và dashboard khi cần; kèm số liệu/phạm vi, bằng chứng/report/artifact, việc còn dở.
- Kết thúc mỗi đợt: ghi report điều đã thực chạy, cập nhật chỉ mục report và templates; đọc lại để khớp nhau rồi trả lời kết quả, kiểm chứng, giới hạn, file thay đổi, bước tiếp và Git. Chưa cập nhật templates thì chưa bàn giao xong.
- Tách việc đã xác minh với ước tính, mục tiêu và phần chưa làm. Không đánh dấu xong chỉ vì có khung code/test pass.

## Dữ liệu và notebook

- Dùng pandas; notebook `.ipynb` là giao diện chính, logic dùng chung với CLI.
- Notebook phải Run All từ kernel sạch, lưu output đã kiểm, có seed/hash, bảng/biểu đồ đọc được; mẫu tự chọn mặc định `not_reviewed`.
- Giữ snapshot nguồn và provenance/revision/license/hash; ID/gold dạng chuỗi, giữ ý nghĩa ký hiệu toán.
- Sửa/loại mẫu phải có ID, hash trước sửa, lý do, trước/sau và bằng chứng; chưa rõ đưa vào review.
- Xử lý trùng/gold mâu thuẫn trước split; cùng nhóm bài không được nằm ở nhiều split của bản đã chốt.
- Báo số dòng và số findings riêng, phân bố nguồn/split, sửa/loại/quarantine và version/hash. Không suy chất lượng toàn bộ từ kiểm schema hoặc mẫu nhỏ.
- Phân biệt câu hỏi với nhãn routing. Response thiếu/lỗi không phải model sai hay nhãn 3.

## Key và model

- Key thật chỉ ở `.env`/môi trường, không có trong `.env.example`, report, notebook/log/commit. Không in secret hoặc dump môi trường.
- Không lấy token xác thực nội bộ Codex/ChatGPT để thay API key. Provider riêng dùng đúng endpoint và API key của chính provider.
- Tách cấu hình/key-loaded, catalog, inference và benchmark; giá/usage chưa xác minh phải ghi `unknown`/`null`, không phải 0.
- Model tham chiếu không tự thay ba tầng hoặc định nghĩa nhãn hiện tại.

## Bàn giao và Git

- Test phù hợp, `git diff --check`, kiểm link và hash read-only trước bàn giao. Không lặp test khi chỉ đổi prose trừ khi có lý do.
- Giai đoạn hiện tại chỉ làm local. Chỉ commit/push/merge khi người dùng yêu cầu lại; không xin phép lại cho thao tác local trong phạm vi đã được giao.

## Agent và subagent

- Mọi subagent phải đọc `AGENTS.md`, `docs/WORKFLOW.md`, `docs/AGENT_TEAM.md`, `docs/templates/README.md`, `docs/templates/progress.md`, `docs/templates/next-steps.md` và tuần được giao. Dùng role trong `.codex/agents/` và mẫu task/result trong `docs/templates/`. **Ngoại lệ (người dùng quyết định 18/12/2026):** worker do autopilot giao (brief gọn) **không** đọc toàn bộ templates; chỉ đọc `AGENTS.md`, đoạn `context_vi` planner đã trích và file của task.
- Sau mỗi kết quả, subagent gửi `templates_delta` gồm task_id/tuần, trạng thái trước-sau, việc đạt/chưa đạt, số liệu/phạm vi và bằng chứng/hash. Coordinator kiểm rồi cập nhật templates ngay; các file tracking chung mặc định chỉ coordinator ghi, reviewer vẫn read-only.
- Chỉ delegate khi người dùng yêu cầu hoặc plan/instructions áp dụng yêu cầu. Coordinator giữ ownership, tích hợp và kết luận; tối đa 3 subagent ngoài parent, không tự spawn thêm tầng con.
- Mỗi file có một writer; reviewer chỉ đọc và trả bằng chứng. Quyền thực tế kế thừa parent, không coi instructions là sandbox riêng.
- **Điều phối mặc định trong OpenCode (hiện hành, 14/12/2026):** agent `hms-coordinator` chạy `hms/deepseek-v4.1-flash-free` làm Coordinator; 8 subagent cùng tên role trong `.opencode/agents/` chạy `codex/gpt-6.3-astra` (medium, riêng `qa_reviewer` high). Coordinator đọc 40 dòng `progress/next-steps`, chọn role bằng `.venv/bin/python scripts/run_worker.py --route`, soạn brief bằng `.venv/bin/python scripts/worker_brief.py`, giao tối đa 3 worker song song, rồi kiểm bằng `--validate`/`--summarize` trước khi cập nhật templates. Worker tự đọc file, tự ghi report dài vào artifact và chỉ trả JSON gọn (≤700 ký tự tóm tắt, ≤1000 ký tự đề xuất) để tiết kiệm quota điều phối. Chi tiết: `docs/templates/plans/hms-worker-flow.md` và `.opencode/worker-contract.md`.
- **Điều phối bằng Antigravity CLI (`agy`):** Phiên Antigravity CLI tại repo này cũng đóng vai trò Coordinator. Khi người dùng gửi yêu cầu bằng ngôn ngữ tự nhiên, Coordinator tự động phân loại:
  - Tác vụ nhẹ 1–2 bước / hỏi đáp / cập nhật `docs/templates/` → Coordinator làm trực tiếp.
  - Tác vụ chuyên môn, đa bước hoặc cần review độc lập → tự động kích hoạt skill `.agents/skills/codex-worker-dispatch/SKILL.md` (và các skill liên quan như `agy-customizations` khi cần), tra cứu định tuyến bằng `python3 scripts/run_worker.py --route "<yêu cầu>"` / `--catalog`, thông báo ngắn role/skill đã chọn rồi chạy tối đa 3 worker song song qua `scripts/run_worker.py` (đọc cấu hình `WORKER_*` từ `.env`, tách biệt hoàn toàn với 3 tầng model của bài toán NLP).

## Autopilot `agy` — kênh worker hiện hành (từ 18/12/2026)

Codex hiện không dùng được; OpenCode không login Google, nên **mọi worker chạy qua Antigravity CLI (`agy`)**,
gọi bằng `scripts/worker_run.py --backend agy` (mặc định). Người dùng đã quyết định: **3 worker song song,
chạy đến hết quota Gemini, vòng lặp được chạy nhiều giờ** (ngoại lệ có chủ đích cho quy tắc "không daemon"),
worker không đọc toàn bộ templates.

- Vòng lặp: `scripts/autopilot.py` (`plan` → `accept` → `start` → `status`/`approve`, dừng bằng file `STOP`).
  Thiết kế, hợp đồng file và giới hạn: `docs/templates/plans/autopilot.md`.
- Model: planner `gemini-4-neon-high` (chỉ đọc); worker `gemini-4-hydrogen-*` mặc định, `gemini-4-neon-medium`
  cho việc nặng; reviewer `gemini-4-neon-medium` (chỉ đọc). Claude trong gói Google không dùng (quota quá ít).
- Task class A tự chạy **và tự duyệt, không hỏi duyệt queue** (người dùng quyết định 18/12/2026: chỉ cần `autopilot.py start` trên run trống); **B chờ `approve`** (file bị pin của job thu nhãn, lệnh kiểm ngoài allowlist, live API,
  gold/split); **C không bao giờ tự chạy** (test-once, commit/push/merge, xoá dữ liệu).
- Cổng bắt buộc trước khi `done`: hợp đồng JSON → phạm vi ghi + lệnh kiểm allowlist + `git diff --check` →
  review độc lập (task có sửa code). Sửa file ngoài phạm vi → `blocked`, không bảo worker hoàn tác.
- Templates vẫn một writer: checkpoint DeepSeek (`opencode run --agent hms-coordinator`) đọc `inbox.jsonl` mỗi
  3 task. Khi autopilot chạy có checkpoint, phiên DeepSeek tương tác không ghi templates.
- Theo trả lời trên forum Google: chạy `agy` bản gốc headless (`-p`/`acp`) tại máy là được phép nếu không
  trích xuất token OAuth; không dùng `agy` như proxy model thô cho vòng agent bên ngoài; mọi phiên dùng chung quota.

## Điều phối worker qua `opencode run` (bắt buộc từ 15/12/2026; nay chỉ dùng khi có model OpenCode khả dụng)

Bài học đo được: subagent nội bộ hay chết vì `upstream_error` (4/8 task trong phiên 15/12). Nguyên nhân đo
được: mỗi lần gọi tốn ~11.900 token input system prompt và 14–35 giây; task thật cần 30–80 tool call nên
một task mất 10–20 phút, dễ đứt giữa đường và **mất trắng**.

Từ nay giao việc chuyên môn bằng **supervisor `scripts/worker_run.py`** (bọc `opencode run` detached), không dùng
subagent cho task dài, không gọi `opencode run` trần:

```bash
.venv/bin/python scripts/worker_run.py launch --task <T> --agent <role> --variant <high|xhigh|max> \
  --brief data/processed/audits/<ngày>/coord-tasks/<T>/brief.md      # thêm --session ses_xxx để nối session cũ
.venv/bin/python scripts/worker_status.py --wait <T1> <T2> <T3> --timeout 540   # chờ MỘT lần
```

Supervisor chạy `setsid`, truyền `--agent/--model` tường minh ở mọi lượt, tự retry lỗi provider (429/5xx) **trong
cùng session** với backoff 60→900 s, và ghi `coord-tasks/<T>/state.json` atomic + heartbeat 15 s:
`RUNNING / RETRY_WAIT / DONE / FAILED / PROVIDER_DOWN`; DONE kèm `result.json`. **Đây là tín hiệu hoàn tất duy
nhất** — không suy "xong" từ process biến mất, log ngừng lớn, `pgrep` hay `ps`.

**Đọc kết quả worker — bắt buộc dùng `scripts/worker_status.py`:** không có `--wait` thì in trạng thái ngay;
`--wait` chặn tới khi mọi task kết thúc hoặc hết `--timeout` (giữ dưới timeout của tool shell). Exit 0 = tất cả DONE,
1 = có FAILED/PROVIDER_DOWN/STALE, 3 = hết giờ còn task chạy (gọi lại). `STALE` = supervisor chết hoặc heartbeat
> 120 s → relaunch với `--session` lấy từ `state.json`. Task cũ (`run*.json` không có `state.json`) được đọc từ
**mọi** `run*.json`; trạng thái `RUNNING?` nghĩa là file vừa được ghi < 120 s, không chắc chắn.

**Sự cố đã chẩn đoán (15/12/2026 18:45) — lý do bỏ cách cũ:** `worker_status.py` cũ dò `coord-tasks/<T>/` trong
argv, nhưng đường dẫn chỉ nằm trong redirect `> run.json` (không thuộc argv) nên **không bao giờ thấy RUNNING**;
chỉ đọc `run.json`. `worker_retry.sh` chỉ tìm verdict trong `run.json/run2/run3` (worker xong ở `run5.json` vẫn bị
nhắc vô hạn), không truyền `--agent/--model` khi nối (có thể chạy bằng agent mặc định `hms-coordinator`), retry
cố định 120 s và đã chạy 27 vòng 503 liên tiếp cho T31–T33. **`worker_retry.sh` ngừng dùng.**

**Kiểm "Phạm vi ghi" trong brief trước khi giao.** `worker_brief.py` gộp phạm vi mặc định của role **với**
các `--file` được nêu (sửa 15/12/2026). Trước bản sửa đó, brief chỉ ghi phạm vi mặc định của role, nên T28/T29/T30
đều trả `.patch` thay vì sửa file. Nếu brief không liệt kê đúng file cần sửa, worker sẽ BLOCKED — đó là hành vi
đúng, không phải lỗi worker.

**Chọn variant theo độ phức tạp (đã đo 15/12/2026, câu toán cần suy luận, `reasoning_tokens`):**

| Variant | reasoning tokens | Dùng khi |
|---|---|---|
| không variant (medium) | 0 | việc nhỏ, rõ ràng (sửa 1 hàm, viết test) |
| `#high` | 193 | trung bình — nhiều file, cần suy luận |
| `#xhigh` | 67 | phức tạp |
| `#max` | 72 | phức tạp nhất, audit, gỡ lỗi sâu |

Variant phải đúng tên, sai sẽ báo `provider.no-route: Variant unavailable`. Lưu ý: với câu dễ (ví dụ `17*23`)
cả `#high`/`#xhigh`/`#max` đều cho `reasoning: 0` — **không phải variant bị bỏ qua**, chỉ là model không cần
suy luận. Muốn kiểm variant có hiệu lực phải dùng câu thật sự khó.

Việc 1–3 file, viết code mới, sửa logic nhỏ: **Coordinator tự làm**, nhanh và rẻ hơn giao worker.
Chỉ giao worker khi cần đọc khối lớn mà Coordinator không nên nạp vào ngữ cảnh.
