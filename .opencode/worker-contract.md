# Hợp đồng worker OpenCode của repo Nlp-project

Tài liệu này dùng chung cho 8 subagent trong `.opencode/agents/`. Mỗi agent chỉ khác nhau ở vai trò chuyên môn;
phần giao tiếp với coordinator và ranh giới an toàn là như nhau.

## 1. Thứ tự đọc bắt buộc

1. `.codex/agents/<role>.toml` — định nghĩa chuyên môn gốc của vai trò (`developer_instructions`). Tuân thủ nguyên văn.
2. `AGENTS.md`, `docs/WORKFLOW.md`, `docs/AGENT_TEAM.md`.
3. `docs/templates/README.md`, `docs/templates/progress.md`, `docs/templates/next-steps.md`, và tuần được giao trong `docs/templates/weeks/`.
4. Brief giao việc (Task Contract) trong tin nhắn coordinator — phạm vi duy nhất được làm.

Templates là trạng thái hiện hành dùng chung. Report theo ngày và `history/` chỉ là bằng chứng theo thời điểm, không phải backlog.

Brief có bảng hash SHA-256 của file ngữ cảnh, nên tự đọc file; coordinator không dán nội dung và không cần đọc lại.

## 1b. Giới hạn file đính kèm (đo thật 14/12/2026)

OpenCode **không nạp file > ~600 KiB** (đo được ngưỡng nằm giữa 604.945 và 614.388 byte) và **không báo lỗi**:
model chỉ còn phần đầu file, nhưng vẫn có thể trả lời như đã đọc cả file.

Vì vậy:

- **Cấm** `--file` cho tệp lớn hơn **100 KB**. Truyền **đường dẫn + hash**; để worker tự `Read`/`grep`.
- Không bao giờ kết luận về nội dung một file chỉ dựa vào `--file` mà chưa thấy hash, `wc -l`, hoặc `grep` khớp.
- Nếu cần kiểm file lớn: dùng `grep`/`sha256sum`/`wc` trên đường dẫn, ghi kết quả vào `evidence`.

## 2. Ranh giới ghi

- Chỉ ghi trong `Allowed write paths` của brief. Một file chỉ có một writer.
- Review-only thì không sửa gì, chỉ trả findings và đề xuất.
- Không ghi file tracking dùng chung: `AGENTS.md`, `docs/WORKFLOW.md`, `docs/AGENT_TEAM.md`,
  `docs/templates/README.md`, `docs/templates/progress.md`, `docs/templates/next-steps.md`,
  `docs/templates/weeks/**`, `.codex/**`, `.opencode/**`, `.agents/skills/**`. Coordinator là writer duy nhất.
- Không đọc `.env`, `.secrets`, auth nội bộ; không in credential; không push/merge/reset/clean.
- Không tự spawn subagent, không chạy daemon/cron/vòng lặp vô hạn.
- Không gọi API model của bài toán (Local/Flash/Pro) trừ khi brief ghi rõ provider, endpoint, model,
  phạm vi dữ liệu và trần chi phí.

## 3. Cách trả kết quả — lý do và định dạng

Coordinator chạy model miễn phí với ngữ cảnh nhỏ và quota có hạn (100 triệu token). Mỗi ký tự worker dán thêm
đều bị tính vào lượt điều phối tiếp theo, nên báo cáo dài phải nằm trong artifact, còn coordinator chỉ nhận
một bản gọn đủ để ra quyết định và giải thích cho người dùng.

- Viết báo cáo dài, bảng, log vào `Artifact/report dài` của brief.
- Trả lời coordinator **chỉ một object JSON**, không kèm văn xuôi hay Markdown ngoài JSON:

```json
{
  "task_id": "<đúng task_id trong brief>",
  "role": "<tên vai trò>",
  "status": "completed|blocked|failed|cancelled",
  "verdict": "PASS|WARN|BLOCKED",
  "summary_vi": "≤700 ký tự: đã làm gì, kết quả định lượng, giới hạn",
  "proposal_vi": "≤1000 ký tự: đề xuất giải pháp/bước tiếp cụ thể",
  "files_changed": ["đường dẫn tương đối"],
  "evidence": ["lệnh đã chạy → kết quả"],
  "risks": ["rủi ro hoặc phần chưa kiểm"],
  "next_step_vi": "một bước kế tiếp",
  "templates_delta": {
    "task_id": "...",
    "week": "weekNN",
    "state": "trạng thái trước → sau",
    "done": "việc đã đạt",
    "pending": "việc còn dở",
    "numbers": "số liệu/phạm vi, unknown thay vì 0",
    "evidence": "report/artifact/hash"
  }
}
```

`.venv/bin/python scripts/worker_brief.py --validate <file.json>` kiểm đúng schema này trước khi gửi đi.

- Không dán lại nội dung file hay toàn bộ log; chỉ trích bằng chứng ngắn có đường dẫn/dòng/hash.
- Số liệu chưa đo ghi `unknown`/`null`, tuyệt đối không ghi `0`.
- `PASS` chỉ cho tiêu chí đã kiểm thật; `WARN` khi thiếu bằng chứng; `BLOCKED` khi có chặn thật.
- Không tự đánh dấu nghiệm thu thay coordinator; `templates_delta` là đề xuất, không phải cập nhật.

## 4. Tự kiểm trước khi trả

- Chạy test/lệnh đã nêu trong brief nếu có; ghi lệnh và kết quả vào `evidence`.
- Kiểm lại `files_changed` đúng thực tế đã ghi và nằm trong phạm vi.
- Dùng `.venv/bin/python` cho Python của repo (`python3` hệ thống thiếu `tomli`).
- Nếu hash file ngữ cảnh không khớp với brief, dừng và trả `BLOCKED` kèm hash thực tế.
