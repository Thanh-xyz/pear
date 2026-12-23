# Smoke test `agy` (Antigravity CLI) làm worker headless

- **Run ID:** `095608-275289-agy-worker-smoke`
- **Ngày (VN):** 2026-12-18 (`Asia/Ho_Chi_Minh`)
- **Trạng thái phạm vi:** **DONE live** — 1 lệnh `agy -p` thật chạy thành công, JSON đúng schema, không ghi file.
- **Liên kết chung:** [Dashboard](../../templates/README.md) · [Tiến độ](../../templates/progress.md) · [Nhiệm vụ](../../templates/next-steps.md)
- **Artifact:** `data/processed/audits/2026-12-18/095608-275289-agy-worker-smoke/{stdout.txt,stderr.txt,smoke_report.json}`

## 1. Câu hỏi cần trả lời

Opencode không hỗ trợ login Google (chỉ API key). Có thể dùng model Google qua `agy` như một worker gọi từ phiên opencode không?

**Trả lời:** Có. `agy` là binary riêng (`~/.local/bin/agy`), dùng phiên OAuth Google đã lưu sẵn, không cần opencode biết gì về auth. Opencode chỉ cần chạy nó như một subprocess shell.

## 2. Việc đã làm

- Tạo `scripts/agy_smoke.py`: dựng lệnh `agy -p` headless, ép JSON schema, đo exit code/thời gian/token, chụp `git status` trước–sau để phát hiện ghi file ngoài ý muốn.
- Có chế độ `--mock` test offline (build_cmd / extract_json / validate) không tốn quota.
- Chạy live 1 lần với `--sandbox --mode plan --print-timeout 150s --disable-slash-commands`, prompt chỉ đọc 5 dòng đầu `docs/templates/progress.md` và trả JSON.

## 3. Kết quả đo được (live)

| Chỉ số | Giá trị |
|---|---|
| Exit code | `0` |
| Trạng thái envelope | `status: SUCCESS`, `num_turns: 1` |
| Thời gian tường | `12,53 s` (agy tự báo `duration_seconds: 10,02`) |
| `conversation_id` | `e9f9b353-bdf1-4279-b17f-d16406a26614` |
| JSON trả về | `{"first_heading":"# Tiến độ project","lines_read":5,"ok":true}` — **đúng schema, giá trị đúng file thật** |
| `structured_output` | Có, tách riêng khỏi `response` (chuỗi) |
| Usage | `input 16.690`, `output 437`, `thinking 354`, **`cache_read 11.299`** (67,7%), `total 17.127` |
| `git status` trước–sau | **Không đổi** (0 file bị ghi) |
| stderr | 1 warning: `--mode plan has no effect while slash command expansion is disabled` |

Quota `agy usage` sau lần chạy: Gemini còn **80%** hạn 5 giờ, **43%** hạn tuần (hết hạn 23/12).

## 4. Kết luận kỹ thuật

1. **Chạy headless được, ổn định, 1 turn 12 s** — đủ nhanh để làm worker, không cần TUI.
2. **Có prompt cache** (`cache_read` 11.299/16.690 ≈ 68%) — khác HMS (0%). Điều này rất quan trọng: worker `agy` đọc nhiều file lặp lại sẽ rẻ hơn nhiều so với worker qua HMS.
3. **`--json-schema` hoạt động thật**: kết quả được ép vào `structured_output`, đúng kiểu hợp đồng `result.json` mà `worker_brief.py --validate` đang kiểm.
4. **`--sandbox` + prompt read-only → không ghi file.** Đây là cấu hình an toàn cho giai đoạn đầu.
5. Envelope JSON của `agy` khác `opencode run --format json`: có `conversation_id` để `--conversation <id>` nối tiếp (tương đương `--session` của supervisor hiện tại).

## 5. Giới hạn và phần chưa kiểm

- **Chưa thử `--mode accept-edits` / `auto`** (worker có quyền ghi) — chưa biết nó có tôn trọng phạm vi ghi không.
- **Chưa thử `--conversation`** để retry cùng phiên (cần cho backoff như `worker_run.py`).
- **Chưa thử `--effort`** và `--model` cụ thể — bảng variant (`gemini-4-neon-high`…) mới chỉ liệt kê, chưa đo `thinking_tokens` theo effort.
- **Chưa nối vào supervisor** (`worker_run.py` hiện hard-code `opencode run`). Chưa có `state.json/--wait` cho `agy`.
- **Chưa đo hành vi khi 429/quota** cạn — chưa biết exit code để supervisor phân loại `PROVIDER_DOWN`.
- Warning `--mode plan` vô hiệu khi tắt slash command: nên bỏ `--mode` khi dùng `--disable-slash-commands`, hoặc thêm biến để bật lại slash.

## 6. Bước tiếp

1. **(Rẻ, đáng làm)** Bỏ `--mode` khỏi lệnh khi `--disable-slash-commands` để hết warning; thêm 1 test `--conversation` nối tiếp để xác nhận resume.
2. **(Cần thiết nếu muốn dùng thật)** Viết `scripts/agy_worker.py` theo khuôn `worker_run.py`: `setsid`, `state.json` atomic, heartbeat 15 s, retry backoff qua `--conversation`, ghi `result.json` để `worker_status.py --wait` đọc chung. Hoặc thêm `--backend agy|opencode` vào supervisor hiện có.
3. **(Trước khi cho ghi file)** Thử 1 task `accept-edits` trên file nháp, kiểm `git status` chỉ đổi đúng file cho phép; nếu không kết luận được thì giữ `--sandbox`.
4. **Cập nhật hợp đồng**: mục "Điều phối worker" trong `AGENTS.md` hiện chỉ nói `opencode run`; nếu chốt dùng `agy` phải bổ sung kênh thứ ba + quy tắc một file một writer.

## 7. Git

Chỉ thay đổi local: thêm `scripts/agy_smoke.py` (untracked), report + artifact mới, cập nhật templates. Không stage/commit/push/merge.
